// ============================================================
// 环球足球赛 2026 - HTML5 Canvas 核心玩法原型
// 用途：快速验证 3D 造世界版本的核心玩法逻辑
// ============================================================

const canvas = document.getElementById('gameCanvas');
const ctx = canvas.getContext('2d');

function resizeCanvas() {
    const container = document.getElementById('game-container');
    canvas.width = container.clientWidth;
    canvas.height = container.clientHeight;
}
window.addEventListener('resize', resizeCanvas);
resizeCanvas();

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

let FIELD = { x: 0, y: 0, w: 0, h: 0 };
let GOAL_WIDTH = 0;
let GOAL_DEPTH = 0;
let PLAYER_RADIUS = 0;
let BALL_RADIUS = 0;
let SCALE = 1;

function updateFieldConstants() {
    const margin = Math.min(canvas.width, canvas.height) * 0.06;
    FIELD.x = margin;
    FIELD.y = margin;
    FIELD.w = canvas.width - margin * 2;
    FIELD.h = canvas.height - margin * 2;
    GOAL_WIDTH = FIELD.h * 0.35;
    GOAL_DEPTH = FIELD.w * 0.035;
    PLAYER_RADIUS = Math.min(FIELD.w, FIELD.h) * 0.022;
    BALL_RADIUS = PLAYER_RADIUS * 0.55;
    SCALE = FIELD.w / 1000;
}

const keys = {};
const touchInput = {
    joystick: { active: false, startX: 0, startY: 0, dx: 0, dy: 0 },
    buttons: { a: false, b: false }
};

window.addEventListener('keydown', (e) => {
    keys[e.key.toLowerCase()] = true;
    if (e.code === 'Space') game.onSpace();
});
window.addEventListener('keyup', (e) => { keys[e.key.toLowerCase()] = false; });

let joystickTouchId = null, buttonATouchId = null, buttonBTouchId = null;
function getTouchPos(touch) {
    const rect = canvas.getBoundingClientRect();
    return new Vec2(
        (touch.clientX - rect.left) * (canvas.width / rect.width),
        (touch.clientY - rect.top) * (canvas.height / rect.height)
    );
}

canvas.addEventListener('touchstart', (e) => {
    e.preventDefault();
    for (let touch of e.changedTouches) {
        const pos = getTouchPos(touch);
        if (pos.x < canvas.width * 0.35 && joystickTouchId === null) {
            joystickTouchId = touch.identifier;
            touchInput.joystick.active = true;
            touchInput.joystick.startX = pos.x;
            touchInput.joystick.startY = pos.y;
        } else if (pos.x > canvas.width * 0.65) {
            const aCenter = new Vec2(canvas.width * 0.75, canvas.height * 0.72);
            const bCenter = new Vec2(canvas.width * 0.88, canvas.height * 0.58);
            if (pos.distance(aCenter) < canvas.width * 0.08 && buttonATouchId === null) {
                buttonATouchId = touch.identifier; touchInput.buttons.a = true;
            } else if (pos.distance(bCenter) < canvas.width * 0.08 && buttonBTouchId === null) {
                buttonBTouchId = touch.identifier; touchInput.buttons.b = true;
            }
        }
    }
}, { passive: false });

canvas.addEventListener('touchmove', (e) => {
    e.preventDefault();
    for (let touch of e.changedTouches) {
        if (touch.identifier === joystickTouchId) {
            const pos = getTouchPos(touch);
            const maxDist = canvas.width * 0.08;
            let dx = pos.x - touchInput.joystick.startX;
            let dy = pos.y - touchInput.joystick.startY;
            const dist = Math.sqrt(dx * dx + dy * dy);
            if (dist > maxDist) { dx = dx * maxDist / dist; dy = dy * maxDist / dist; }
            touchInput.joystick.dx = dx / maxDist;
            touchInput.joystick.dy = dy / maxDist;
        }
    }
}, { passive: false });

canvas.addEventListener('touchend', (e) => {
    e.preventDefault();
    for (let touch of e.changedTouches) {
        if (touch.identifier === joystickTouchId) {
            joystickTouchId = null;
            touchInput.joystick.active = false;
            touchInput.joystick.dx = 0; touchInput.joystick.dy = 0;
        }
        if (touch.identifier === buttonATouchId) { buttonATouchId = null; touchInput.buttons.a = false; }
        if (touch.identifier === buttonBTouchId) { buttonBTouchId = null; touchInput.buttons.b = false; }
    }
}, { passive: false });

class Ball {
    constructor() { this.reset(); }
    reset() {
        this.pos = new Vec2(0, 0);
        this.vel = new Vec2(0, 0);
        this.radius = BALL_RADIUS;
        this.z = 0; this.vz = 0;
        this.controlCooldown = 0;
        this.lastKicker = null;
    }
    update() {
        this.pos = this.pos.add(this.vel);
        this.vel = this.vel.mul(0.99);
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
    draw(ctx) {
        const bounceScale = 1 + this.z * 0.015;
        const r = this.radius * bounceScale;
        ctx.fillStyle = 'rgba(0,0,0,0.2)';
        ctx.beginPath();
        ctx.ellipse(this.pos.x, this.pos.y + this.radius * 0.6, r * 0.9, r * 0.4, 0, 0, Math.PI * 2);
        ctx.fill();
        const grad = ctx.createRadialGradient(this.pos.x - r*0.3, this.pos.y - r*0.3, 0, this.pos.x, this.pos.y, r);
        grad.addColorStop(0, '#fff'); grad.addColorStop(0.5, '#f0f0f0'); grad.addColorStop(1, '#ccc');
        ctx.fillStyle = grad;
        ctx.beginPath(); ctx.arc(this.pos.x, this.pos.y - this.z, r, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#1a1a1a';
        ctx.beginPath(); ctx.arc(this.pos.x, this.pos.y - this.z, r * 0.35, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = '#1a1a1a'; ctx.lineWidth = 1.5;
        for (let i = 0; i < 5; i++) {
            const angle = (i / 5) * Math.PI * 2 + Date.now() * 0.002;
            ctx.beginPath();
            ctx.moveTo(this.pos.x, this.pos.y - this.z);
            ctx.lineTo(this.pos.x + Math.cos(angle) * r, this.pos.y - this.z + Math.sin(angle) * r);
            ctx.stroke();
        }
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
    getColor() { return this.team === BLUE_TEAM ? '#38BDF8' : '#FB7185'; }
    getDarkColor() { return this.team === BLUE_TEAM ? '#0284C7' : '#E11D48'; }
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
    draw(ctx) {
        const x = this.pos.x, y = this.pos.y, r = this.radius;
        ctx.fillStyle = 'rgba(0,0,0,0.25)';
        ctx.beginPath(); ctx.ellipse(x, y + r * 0.5, r * 0.9, r * 0.35, 0, 0, Math.PI * 2); ctx.fill();
        const grad = ctx.createRadialGradient(x - r*0.3, y - r*0.4, 0, x, y, r);
        grad.addColorStop(0, this.getColor()); grad.addColorStop(1, this.getDarkColor());
        ctx.fillStyle = grad;
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#fff'; ctx.font = `bold ${r}px sans-serif`;
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText(this.role === 'keeper' ? 'GK' : '', x, y);
        ctx.strokeStyle = 'rgba(255,255,255,0.8)'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + Math.cos(this.angle) * r * 0.8, y + Math.sin(this.angle) * r * 0.8); ctx.stroke();
        if (this.isHuman) {
            ctx.strokeStyle = '#F59E0B'; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.arc(x, y, r + 3, 0, Math.PI * 2); ctx.stroke();
        }
    }
}

class Game {
    constructor() {
        this.state = 'start';
        this.score = [0, 0]; this.timer = MATCH_DURATION;
        this.ball = new Ball(); this.players = []; this.humanPlayer = null;
        this.lastGoalTeam = null; this.messageTimer = 0; this.stadium = 'usa';
        this.initPlayers(); this.resetPositions();
        this.loop = this.loop.bind(this); requestAnimationFrame(this.loop);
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
        this.humanPlayer = this.players[1]; this.humanPlayer.isHuman = true;
    }
    resetPositions() {
        updateFieldConstants();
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
    onSpace() { if (this.state === 'start' || this.state === 'ended') this.startMatch(); }
    startMatch() {
        this.score = [0, 0]; this.timer = MATCH_DURATION; this.state = 'countdown';
        this.resetPositions(); this.showMessage('环球足球赛 2026<br>按空格开始', 1500);
        setTimeout(() => { if (this.state === 'countdown') this.state = 'playing'; }, 1500);
    }
    showMessage(html, duration = 2000) {
        const msgEl = document.getElementById('message');
        msgEl.innerHTML = html; msgEl.classList.add('show');
        if (duration > 0) setTimeout(() => msgEl.classList.remove('show'), duration);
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
    humanPass() {
        const owner = this.ballOwner();
        if (owner && owner.isHuman && owner.canKick()) {
            const target = this.findBestPassTarget(owner);
            if (target) {
                const dir = target.pos.sub(owner.pos);
                const dist = dir.length();
                const power = clamp(dist / SCALE * 0.08, 6, 10);
                this.ball.kick(dir, power, owner); owner.kickCooldown = 20; owner.energy += 1;
            }
        }
    }
    humanShoot() {
        const owner = this.ballOwner();
        if (owner && owner.isHuman && owner.canKick()) {
            const goalX = owner.team === BLUE_TEAM ? FIELD.x + FIELD.w : FIELD.x;
            const goalY = FIELD.y + FIELD.h / 2;
            const distToGoal = Math.abs(owner.pos.x - goalX);
            const accuracyFactor = clamp(1 - distToGoal / (FIELD.w * 0.3), 0.35, 1);
            const maxOffset = GOAL_WIDTH * 0.5 * (1 - accuracyFactor * 0.8);
            const target = new Vec2(goalX, goalY + (Math.random() - 0.5) * maxOffset * 2);
            const dir = target.sub(owner.pos);
            let power = 14 + Math.random() * 2 + accuracyFactor * 3;
            if (owner.energy >= 3) { power += 4; owner.energy = 0; this.showMessage('超级射门！', 1000); }
            this.ball.kick(dir, power, owner); owner.kickCooldown = 25;
        }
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

            // 守门员只有在球接近球门或朝球门移动时才积极防守
            const shouldDefend = distToBall < FIELD.w * 0.28 || ballMovingToGoal;

            let targetX, targetY;
            if (shouldDefend) {
                // 预测球到达球门线时的 y 位置
                const timeToGoal = Math.abs(ball.pos.x - myGoal.x) / Math.max(Math.abs(ball.vel.x), 2 * SCALE);
                const predictedY = ball.pos.y + ball.vel.y * timeToGoal * 0.3 + (Math.random() - 0.5) * GOAL_WIDTH * 0.15;
                targetX = myGoal.x + clamp(toBall.x * 0.15, -GOAL_DEPTH, GOAL_DEPTH);
                targetY = clamp(predictedY, myGoal.y - GOAL_WIDTH * 0.12, myGoal.y + GOAL_WIDTH * 0.12);
            } else {
                // 守门员回到球门中央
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
                this.log && this.log({ type: 'shot', team: player.team, player: player.name, dist: (distToGoal / SCALE).toFixed(0) });
            } else if (openScore < 12 || distToGoal > FIELD.w * 0.4) {
                const target = this.findBestPassTarget(player);
                if (target) {
                    const dir = target.pos.sub(player.pos), dist = dir.length();
                    const power = clamp(dist / SCALE * 0.08, 6, 9);
                    this.ball.kick(dir, power, player); player.kickCooldown = 20;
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

        // 红队进球（球进入右侧球门）
        if (this.ball.pos.x > FIELD.x + FIELD.w && this.ball.pos.y > goalTop && this.ball.pos.y < goalBottom) {
            return RED_TEAM;
        }
        // 蓝队进球（球进入左侧球门）
        if (this.ball.pos.x < FIELD.x && this.ball.pos.y > goalTop && this.ball.pos.y < goalBottom) {
            return BLUE_TEAM;
        }
        return -1;
    }
    update() {
        if (this.state === 'start' || this.state === 'ended') return;
        if (this.state === 'countdown') return;

        // 人类玩家输入
        const human = this.humanPlayer;
        let moveDir = new Vec2(0, 0);
        if (keys['arrowleft'] || keys['a']) moveDir.x -= 1;
        if (keys['arrowright'] || keys['d']) moveDir.x += 1;
        if (keys['arrowup'] || keys['w']) moveDir.y -= 1;
        if (keys['arrowdown'] || keys['s']) moveDir.y += 1;

        // 触摸摇杆
        if (touchInput.joystick.active) {
            moveDir = new Vec2(touchInput.joystick.dx, touchInput.joystick.dy);
        }

        const sprint = keys['shift'];
        human.move(moveDir, sprint);

        // 传球/射门
        if (keys['k'] || keys['z'] || touchInput.buttons.a) { this.humanPass(); }
        if (keys['l'] || keys['x'] || touchInput.buttons.b) { this.humanShoot(); }

        // AI 更新
        // 打乱更新顺序，避免蓝队始终先手优势
        const updateOrder = shuffleArray([...this.players]);
        for (let p of updateOrder) {
            if (!p.isHuman) this.aiDecision(p);
            p.update();
        }

        // 球更新
        this.ball.update();
        this.handlePlayerBallCollisions();

        // 进球检测
        const goalTeam = this.checkGoal();
        if (goalTeam >= 0) {
            this.score[goalTeam]++;
            this.lastGoalTeam = goalTeam;
            const teamName = goalTeam === BLUE_TEAM ? '蓝队' : '红队';
            this.showMessage(`⚽ ${teamName}进球！`, 2000);
            this.state = 'goal';
            setTimeout(() => { this.resetPositions(); this.state = 'playing'; }, 2000);
        }

        // 计时器
        if (this.state === 'playing') {
            this.timer -= 1/60;
            if (this.timer <= 0) {
                this.timer = 0;
                this.state = 'ended';
                const winner = this.score[BLUE_TEAM] > this.score[RED_TEAM] ? '蓝队获胜' :
                               this.score[RED_TEAM] > this.score[BLUE_TEAM] ? '红队获胜' : '平局';
                this.showMessage(`比赛结束！<br>${winner}<br>按空格重新开始`, 0);
            }
        }

        document.getElementById('score-blue').textContent = this.score[BLUE_TEAM];
        document.getElementById('score-red').textContent = this.score[RED_TEAM];
        document.getElementById('timer').textContent = Math.ceil(this.timer);
    }
    drawField() {
        // 草地
        const grad = ctx.createLinearGradient(FIELD.x, FIELD.y, FIELD.x, FIELD.y + FIELD.h);
        grad.addColorStop(0, '#2E7D32'); grad.addColorStop(1, '#1B5E20');
        ctx.fillStyle = grad;
        ctx.fillRect(FIELD.x, FIELD.y, FIELD.w, FIELD.h);

        // 条纹
        ctx.fillStyle = 'rgba(255,255,255,0.03)';
        const stripeW = FIELD.w / 10;
        for (let i = 0; i < 10; i += 2) {
            ctx.fillRect(FIELD.x + i * stripeW, FIELD.y, stripeW, FIELD.h);
        }

        // 边线
        ctx.strokeStyle = 'rgba(255,255,255,0.6)';
        ctx.lineWidth = 3;
        ctx.strokeRect(FIELD.x, FIELD.y, FIELD.w, FIELD.h);

        // 中线
        ctx.beginPath();
        ctx.moveTo(FIELD.x + FIELD.w / 2, FIELD.y);
        ctx.lineTo(FIELD.x + FIELD.w / 2, FIELD.y + FIELD.h);
        ctx.stroke();

        // 中圈
        ctx.beginPath();
        ctx.arc(FIELD.x + FIELD.w / 2, FIELD.y + FIELD.h / 2, FIELD.w * 0.12, 0, Math.PI * 2);
        ctx.stroke();

        // 禁区
        const boxW = FIELD.w * 0.16, boxH = FIELD.h * 0.55;
        ctx.strokeRect(FIELD.x, FIELD.y + (FIELD.h - boxH) / 2, boxW, boxH);
        ctx.strokeRect(FIELD.x + FIELD.w - boxW, FIELD.y + (FIELD.h - boxH) / 2, boxW, boxH);

        // 球门
        const goalTop = FIELD.y + FIELD.h / 2 - GOAL_WIDTH / 2;
        ctx.fillStyle = 'rgba(255,255,255,0.15)';
        ctx.fillRect(FIELD.x - GOAL_DEPTH, goalTop, GOAL_DEPTH, GOAL_WIDTH);
        ctx.fillRect(FIELD.x + FIELD.w, goalTop, GOAL_DEPTH, GOAL_WIDTH);

        // 球门网效果
        ctx.strokeStyle = 'rgba(255,255,255,0.3)';
        ctx.lineWidth = 1;
        const netSpacing = 8;
        for (let y = goalTop; y <= goalTop + GOAL_WIDTH; y += netSpacing) {
            ctx.beginPath(); ctx.moveTo(FIELD.x - GOAL_DEPTH, y); ctx.lineTo(FIELD.x, y); ctx.stroke();
            ctx.beginPath(); ctx.moveTo(FIELD.x + FIELD.w, y); ctx.lineTo(FIELD.x + FIELD.w + GOAL_DEPTH, y); ctx.stroke();
        }
    }
    drawMobileControls() {
        if (!('ontouchstart' in window)) return;

        // 摇杆
        if (touchInput.joystick.active) {
            const sx = touchInput.joystick.startX, sy = touchInput.joystick.startY;
            const maxR = canvas.width * 0.08;
            ctx.fillStyle = 'rgba(255,255,255,0.2)';
            ctx.beginPath(); ctx.arc(sx, sy, maxR, 0, Math.PI * 2); ctx.fill();
            ctx.fillStyle = 'rgba(255,255,255,0.5)';
            const jx = sx + touchInput.joystick.dx * maxR;
            const jy = sy + touchInput.joystick.dy * maxR;
            ctx.beginPath(); ctx.arc(jx, jy, maxR * 0.4, 0, Math.PI * 2); ctx.fill();
        } else {
            const sx = canvas.width * 0.15, sy = canvas.height * 0.75;
            const r = canvas.width * 0.08;
            ctx.fillStyle = 'rgba(255,255,255,0.1)';
            ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); ctx.fill();
            ctx.strokeStyle = 'rgba(255,255,255,0.3)'; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); ctx.stroke();
        }

        // A 按钮
        const aCenter = new Vec2(canvas.width * 0.75, canvas.height * 0.72);
        const r = canvas.width * 0.08;
        ctx.fillStyle = touchInput.buttons.a ? 'rgba(56,189,248,0.6)' : 'rgba(56,189,248,0.3)';
        ctx.beginPath(); ctx.arc(aCenter.x, aCenter.y, r, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#fff'; ctx.font = `bold ${r}px sans-serif`;
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText('A', aCenter.x, aCenter.y);

        // B 按钮
        const bCenter = new Vec2(canvas.width * 0.88, canvas.height * 0.58);
        ctx.fillStyle = touchInput.buttons.b ? 'rgba(245,158,11,0.6)' : 'rgba(245,158,11,0.3)';
        ctx.beginPath(); ctx.arc(bCenter.x, bCenter.y, r, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#fff';
        ctx.fillText('B', bCenter.x, bCenter.y);
    }
    draw() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        this.drawField();

        // 绘制球员（按 y 排序实现简单遮挡）
        const drawables = [...this.players, this.ball];
        drawables.sort((a, b) => a.pos.y - b.pos.y);
        for (let d of drawables) d.draw(ctx);

        this.drawMobileControls();
    }
    loop() {
        this.update();
        this.draw();
        requestAnimationFrame(this.loop);
    }
}

const game = new Game();
