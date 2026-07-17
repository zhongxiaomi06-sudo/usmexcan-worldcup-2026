// ============================================================
// 环球足球赛 2026 - Node.js 核心玩法模拟
// 用途：在不依赖浏览器的情况下运行多场游戏，收集统计数据
// ============================================================

class Vec2 {
    constructor(x, y) { this.x = x; this.y = y; }
    add(v) { return new Vec2(this.x + v.x, this.y + v.y); }
    sub(v) { return new Vec2(this.x - v.x, this.y - v.y); }
    mul(s) { return new Vec2(this.x * s, this.y * s); }
    length() { return Math.sqrt(this.x * this.x + this.y * this.y); }
    normalize() {
        const len = this.length();
        return len > 0.001 ? new Vec2(this.x / len, this.y / len) : new Vec2(0, 0);
    }
    distance(v) { return this.sub(v).length(); }
    clamp(maxLen) {
        const len = this.length();
        if (len > maxLen && len > 0) return this.mul(maxLen / len);
        return new Vec2(this.x, this.y);
    }
}

function clamp(val, min, max) { return Math.max(min, Math.min(max, val)); }

function shuffleArray(array) {
    for (let i = array.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [array[i], array[j]] = [array[j], array[i]];
    }
    return array;
}

const MATCH_DURATION = 60;
const BLUE_TEAM = 0;
const RED_TEAM = 1;

// 固定画布尺寸用于模拟
const FIELD = { x: 60, y: 36, w: 880, h: 528 };
const GOAL_WIDTH = FIELD.h * 0.35;
const GOAL_DEPTH = FIELD.w * 0.035;
const PLAYER_RADIUS = Math.min(FIELD.w, FIELD.h) * 0.022;
const BALL_RADIUS = PLAYER_RADIUS * 0.55;
const SCALE = FIELD.w / 1000;

class Ball {
    constructor() { this.reset(); }
    reset() {
        this.pos = new Vec2(0, 0); this.vel = new Vec2(0, 0);
        this.radius = BALL_RADIUS; this.z = 0; this.vz = 0;
        this.controlCooldown = 0; this.lastKicker = null;
    }
    update() {
        this.pos = this.pos.add(this.vel); this.vel = this.vel.mul(0.99);
        if (this.vel.length() < 0.05) this.vel = new Vec2(0, 0);
        this.z += this.vz; this.vz -= 0.5;
        if (this.z <= 0) { this.z = 0; this.vz = -this.vz * 0.5; if (Math.abs(this.vz) < 0.5) this.vz = 0; }
        if (this.controlCooldown > 0) this.controlCooldown--;

        if (this.pos.x - this.radius < FIELD.x) { this.pos.x = FIELD.x + this.radius; this.vel.x = -this.vel.x * 0.7; }
        if (this.pos.x + this.radius > FIELD.x + FIELD.w) { this.pos.x = FIELD.x + FIELD.w - this.radius; this.vel.x = -this.vel.x * 0.7; }

        const goalTop = FIELD.y + FIELD.h / 2 - GOAL_WIDTH / 2;
        const goalBottom = FIELD.y + FIELD.h / 2 + GOAL_WIDTH / 2;
        if (this.pos.y - this.radius < FIELD.y) {
            if (!(this.pos.x < FIELD.x + GOAL_DEPTH && this.pos.y > goalTop && this.pos.y < goalBottom)) {
                this.pos.y = FIELD.y + this.radius; this.vel.y = -this.vel.y * 0.7;
            }
        }
        if (this.pos.y + this.radius > FIELD.y + FIELD.h) {
            if (!(this.pos.x > FIELD.x + FIELD.w - GOAL_DEPTH && this.pos.y > goalTop && this.pos.y < goalBottom)) {
                this.pos.y = FIELD.y + FIELD.h - this.radius; this.vel.y = -this.vel.y * 0.7;
            }
        }
    }
    kick(direction, power, kicker = null) {
        this.vel = direction.normalize().mul(power * SCALE);
        this.vz = 6;
        this.controlCooldown = 15;
        this.lastKicker = kicker;
    }
}

class Player {
    constructor(x, y, team, role, name) {
        this.pos = new Vec2(x, y); this.vel = new Vec2(0, 0);
        this.team = team; this.role = role; this.name = name;
        this.radius = PLAYER_RADIUS; this.angle = 0;
        this.kickCooldown = 0; this.isHuman = false; this.energy = 0;
        this.speed = role === 'keeper' ? 1.5 : 4.8;
    }
    reset(x, y) { this.pos = new Vec2(x, y); this.vel = new Vec2(0, 0); this.kickCooldown = 0; this.energy = 0; }
    move(direction, sprint = false) {
        const maxSpeed = sprint ? this.speed * 1.4 : this.speed;
        const targetVel = direction.normalize().mul(maxSpeed * SCALE);
        this.vel = this.vel.mul(0.75).add(targetVel.mul(0.25));
        this.pos = this.pos.add(this.vel);
        if (direction.length() > 0.1) this.angle = Math.atan2(direction.y, direction.x);
        this.pos.x = clamp(this.pos.x, FIELD.x + this.radius, FIELD.x + FIELD.w - this.radius);
        this.pos.y = clamp(this.pos.y, FIELD.y + this.radius, FIELD.y + FIELD.h - this.radius);
        if (this.role === 'keeper') {
            const halfX = FIELD.x + FIELD.w / 2;
            if (this.team === BLUE_TEAM) this.pos.x = clamp(this.pos.x, FIELD.x + this.radius, halfX - this.radius);
            else this.pos.x = clamp(this.pos.x, halfX + this.radius, FIELD.x + FIELD.w - this.radius);
        }
    }
    update() { this.vel = this.vel.mul(0.88); this.pos = this.pos.add(this.vel); if (this.kickCooldown > 0) this.kickCooldown--; }
    canKick() { return this.kickCooldown <= 0; }
}

class SimulationMatch {
    constructor(matchId) {
        this.matchId = matchId;
        this.state = 'countdown';
        this.score = [0, 0];
        this.timer = MATCH_DURATION;
        this.ball = new Ball();
        this.players = [];
        this.events = [];
        this.frame = 0;
        this.totalFrames = 0;
        this.goalFrame = null;
        this.initPlayers();
        this.resetPositions();
    }

    initPlayers() {
        this.players = [];
        this.players.push(new Player(0, 0, BLUE_TEAM, 'keeper', '蓝GK'));
        this.players.push(new Player(0, 0, BLUE_TEAM, 'field', '蓝1'));
        this.players.push(new Player(0, 0, BLUE_TEAM, 'field', '蓝2'));
        this.players.push(new Player(0, 0, BLUE_TEAM, 'field', '蓝3'));
        this.players.push(new Player(0, 0, RED_TEAM, 'keeper', '红GK'));
        this.players.push(new Player(0, 0, RED_TEAM, 'field', '红1'));
        this.players.push(new Player(0, 0, RED_TEAM, 'field', '红2'));
        this.players.push(new Player(0, 0, RED_TEAM, 'field', '红3'));
    }

    resetPositions() {
        const cx = FIELD.x + FIELD.w / 2, cy = FIELD.y + FIELD.h / 2;
        this.players[0].reset(FIELD.x + FIELD.w * 0.08, cy);
        this.players[1].reset(cx - FIELD.w * 0.15, cy - FIELD.h * 0.18);
        this.players[2].reset(cx - FIELD.w * 0.12, cy + FIELD.h * 0.18);
        this.players[3].reset(cx - FIELD.w * 0.05, cy);
        this.players[4].reset(FIELD.x + FIELD.w * 0.92, cy);
        this.players[5].reset(cx + FIELD.w * 0.15, cy + FIELD.h * 0.18);
        this.players[6].reset(cx + FIELD.w * 0.12, cy - FIELD.h * 0.18);
        this.players[7].reset(cx + FIELD.w * 0.05, cy);
        this.ball.reset();
    }

    log(event) {
        this.events.push({ frame: this.frame, time: (MATCH_DURATION - this.timer).toFixed(1), ...event });
    }

    findBestPassTarget(player) {
        let best = null, bestScore = -Infinity;
        const opponentGoal = new Vec2(player.team === BLUE_TEAM ? FIELD.x + FIELD.w : FIELD.x, FIELD.y + FIELD.h / 2);
        for (let p of this.players) {
            if (p.team === player.team && p !== player) {
                const dist = p.pos.distance(player.pos);
                if (dist < player.radius * 2) continue;
                const toGoal = opponentGoal.sub(p.pos).length();
                const openScore = this.getOpennessScore(p);
                const score = openScore * 2 - toGoal * 0.003 - dist * 0.002;
                if (score > bestScore) { bestScore = score; best = p; }
            }
        }
        return best;
    }

    getOpennessScore(player) {
        let score = 100;
        for (let p of this.players) {
            if (p.team !== player.team) {
                const dist = p.pos.distance(player.pos);
                if (dist < 100 * SCALE) score -= (100 * SCALE - dist);
            }
        }
        return Math.max(0, score);
    }

    ballOwner() {
        if (this.ball.controlCooldown > 0) return null;
        let owner = null, minDist = Infinity;
        for (let p of this.players) {
            const dist = p.pos.distance(this.ball.pos);
            if (dist < p.radius + this.ball.radius + 4 && dist < minDist) {
                minDist = dist;
                owner = p;
            }
        }
        return owner;
    }

    aiDecision(player) {
        const ball = this.ball, owner = this.ballOwner();
        const myGoal = new Vec2(player.team === BLUE_TEAM ? FIELD.x : FIELD.x + FIELD.w, FIELD.y + FIELD.h / 2);
        const opponentGoal = new Vec2(player.team === BLUE_TEAM ? FIELD.x + FIELD.w : FIELD.x, FIELD.y + FIELD.h / 2);

        if (player.role === 'keeper') {
            const toBall = ball.pos.sub(myGoal);
            const distToBall = toBall.length();
            const ballMovingToGoal = (player.team === BLUE_TEAM && ball.vel.x < -0.5) ||
                                      (player.team === RED_TEAM && ball.vel.x > 0.5);

            const shouldDefend = distToBall < FIELD.w * 0.28 || ballMovingToGoal;

            let targetX, targetY;
            if (shouldDefend) {
                const timeToGoal = Math.abs(ball.pos.x - myGoal.x) / Math.max(Math.abs(ball.vel.x), 2 * SCALE);
                const predictedY = ball.pos.y + ball.vel.y * timeToGoal * 0.3 + (Math.random() - 0.5) * GOAL_WIDTH * 0.15;
                targetX = myGoal.x + clamp(toBall.x * 0.15, -GOAL_DEPTH, GOAL_DEPTH);
                targetY = clamp(predictedY, myGoal.y - GOAL_WIDTH * 0.12, myGoal.y + GOAL_WIDTH * 0.12);
            } else {
                targetX = myGoal.x;
                targetY = myGoal.y;
            }
            player.move(new Vec2(targetX, targetY).sub(player.pos), false);
            if (player.pos.distance(ball.pos) < player.radius + ball.radius + 2 && player.canKick()) {
                this.ball.kick(opponentGoal.sub(player.pos), 8, player); player.kickCooldown = 55;
            }
            return;
        }

        let targetPos, sprint = false;
        if (owner === player) {
            const toGoal = opponentGoal.sub(player.pos), distToGoal = toGoal.length();
            const openScore = this.getOpennessScore(player);
            if ((distToGoal < FIELD.w * 0.28 && openScore > 5) || distToGoal < FIELD.w * 0.12) {
                const accuracyFactor = clamp(1 - distToGoal / (FIELD.w * 0.35), 0.4, 1);
                const maxOffset = GOAL_WIDTH * 0.5 * (1 - accuracyFactor * 0.85);
                const target = new Vec2(opponentGoal.x, opponentGoal.y + (Math.random() - 0.5) * maxOffset * 2);
                const dir = target.sub(player.pos);
                const power = 14 + Math.random() * 2 + accuracyFactor * 3;
                this.ball.kick(dir, power, player); player.kickCooldown = 25;
                this.log({ type: 'shot', team: player.team, player: player.name, dist: (distToGoal / SCALE).toFixed(0) });
            } else if (openScore < 12 || distToGoal > FIELD.w * 0.4) {
                const target = this.findBestPassTarget(player);
                if (target) {
                    const dir = target.pos.sub(player.pos), dist = dir.length();
                    const power = clamp(dist / SCALE * 0.08, 6, 9);
                    this.ball.kick(dir, power, player); player.kickCooldown = 20;
                    this.log({ type: 'pass', team: player.team, from: player.name, to: target.name });
                } else { targetPos = opponentGoal; sprint = true; }
            } else { targetPos = opponentGoal; sprint = distToGoal > FIELD.w * 0.3; }
        } else if (!owner) { targetPos = ball.pos; sprint = true; }
        else if (owner.team === player.team) {
            const toGoal = opponentGoal.sub(owner.pos);
            const supportDir = new Vec2(-toGoal.y, toGoal.x).normalize();
            const side = (player.name.includes('1') ? 1 : -1);
            targetPos = owner.pos.add(toGoal.normalize().mul(FIELD.w * 0.15)).add(supportDir.mul(FIELD.w * 0.12 * side));
        } else {
            const ballToGoal = myGoal.sub(ball.pos);
            targetPos = ball.pos.add(ballToGoal.normalize().mul(FIELD.w * 0.08));
            sprint = ball.pos.distance(myGoal) < FIELD.w * 0.4;
            if (player.pos.distance(ball.pos) < player.radius + ball.radius + 8 && player.canKick()) {
                const stealDir = opponentGoal.sub(player.pos).normalize().add(ball.vel.normalize().mul(-0.5));
                this.ball.kick(stealDir, 7, player); player.kickCooldown = 20;
            }
        }
        if (targetPos) player.move(targetPos.sub(player.pos), sprint);
    }

    handlePlayerBallCollisions() {
        for (let p of this.players) {
            const dist = p.pos.distance(this.ball.pos);
            const minDist = p.radius + this.ball.radius;
            if (dist < minDist) {
                const pushDir = this.ball.pos.sub(p.pos).normalize();
                this.ball.pos = p.pos.add(pushDir.mul(minDist + 1));
                if (this.ball.vel.length() < 2 * SCALE && pushDir.length() > 0) {
                    this.ball.vel = pushDir.mul(2 * SCALE);
                }
            }
        }
    }

    checkGoal() {
        const goalTop = FIELD.y + FIELD.h / 2 - GOAL_WIDTH / 2;
        const goalBottom = FIELD.y + FIELD.h / 2 + GOAL_WIDTH / 2;
        if (this.ball.pos.x > FIELD.x + FIELD.w && this.ball.pos.y > goalTop && this.ball.pos.y < goalBottom) return RED_TEAM;
        if (this.ball.pos.x < FIELD.x && this.ball.pos.y > goalTop && this.ball.pos.y < goalBottom) return BLUE_TEAM;
        return -1;
    }

    update() {
        if (this.state === 'ended') return;

        const updateOrder = shuffleArray([...this.players]);
        for (let p of updateOrder) {
            this.aiDecision(p);
            p.update();
        }

        this.ball.update();
        this.handlePlayerBallCollisions();

        const goalTeam = this.checkGoal();
        if (goalTeam >= 0) {
            this.score[goalTeam]++;
            this.log({ type: 'goal', team: goalTeam, score: [...this.score] });
            this.state = 'goal';
            this.goalFrame = this.frame;
            this.resetPositions();
            this.state = 'playing';
        }

        if (this.state === 'playing') {
            this.timer -= 1/60;
            if (this.timer <= 0) {
                this.timer = 0;
                this.state = 'ended';
            }
        }
        this.frame++;
    }

    runFullMatch() {
        this.state = 'playing';
        while (this.state !== 'ended' && this.frame < 3600) { // 最多 60 秒 @ 60fps
            this.update();
        }
        this.totalFrames = this.frame;
        return {
            matchId: this.matchId,
            score: [...this.score],
            winner: this.score[BLUE_TEAM] > this.score[RED_TEAM] ? 'BLUE' :
                    this.score[RED_TEAM] > this.score[BLUE_TEAM] ? 'RED' : 'DRAW',
            totalFrames: this.totalFrames,
            events: this.events
        };
    }
}

// ===================== 运行多场模拟 =====================
const NUM_MATCHES = 20;
const results = [];
let blueWins = 0, redWins = 0, draws = 0;
let totalGoals = 0;
let totalShots = 0, totalPasses = 0;
let goalTimes = [];

for (let i = 0; i < NUM_MATCHES; i++) {
    const match = new SimulationMatch(i + 1);
    const result = match.runFullMatch();
    results.push(result);

    if (result.winner === 'BLUE') blueWins++;
    else if (result.winner === 'RED') redWins++;
    else draws++;

    const goals = result.score[BLUE_TEAM] + result.score[RED_TEAM];
    totalGoals += goals;

    for (let ev of result.events) {
        if (ev.type === 'shot') totalShots++;
        if (ev.type === 'pass') totalPasses++;
        if (ev.type === 'goal') goalTimes.push(parseFloat(ev.time));
    }
}

// ===================== 输出统计报告 =====================
console.log('\n========== 环球足球赛 2026 - 核心玩法模拟报告 ==========');
console.log(`模拟场数：${NUM_MATCHES}`);
console.log(`蓝队胜：${blueWins} | 红队胜：${redWins} | 平局：${draws}`);
console.log(`总进球：${totalGoals} | 场均进球：${(totalGoals / NUM_MATCHES).toFixed(2)}`);
console.log(`总射门：${totalShots} | 总传球：${totalPasses}`);
console.log(`射门转化率：${totalShots > 0 ? ((totalGoals / totalShots) * 100).toFixed(1) : 0}%`);
if (goalTimes.length > 0) {
    const avgTime = goalTimes.reduce((a, b) => a + b, 0) / goalTimes.length;
    const firstGoal = Math.min(...goalTimes);
    console.log(`平均进球时间：${avgTime.toFixed(1)}s | 最快进球：${firstGoal.toFixed(1)}s`);
}

console.log('\n--- 最近 5 场比赛结果 ---');
for (let i = Math.max(0, results.length - 5); i < results.length; i++) {
    const r = results[i];
    console.log(`第 ${r.matchId} 场：蓝 ${r.score[BLUE_TEAM]} - ${r.score[RED_TEAM]} 红 | 胜者：${r.winner}`);
}

console.log('\n--- 第 1 场详细事件日志 ---');
for (let ev of results[0].events) {
    if (ev.type === 'goal') {
        console.log(`[${ev.time}s] ⚽ 进球！比分 ${ev.score[BLUE_TEAM]} - ${ev.score[RED_TEAM]}`);
    } else if (ev.type === 'shot') {
        console.log(`[${ev.time}s] 🎯 ${ev.player} 射门（距离 ${ev.dist}）`);
    } else if (ev.type === 'pass') {
        // console.log(`[${ev.time}s] ↔ ${ev.from} 传给 ${ev.to}`);
    }
}
console.log('========================================================\n');

// 导出结果供其他脚本使用
module.exports = { SimulationMatch, results };
