# 交互脚本参考手册

> 本手册提供足球小游戏中常见交互系统的脚本参考。主要使用 **Cocos Creator 3.x TypeScript** 语法编写，可移植到造世界编辑器或其他游戏引擎中使用。
> 如果造世界编辑器使用其他脚本语言（如 Lua / JavaScript / 可视化脚本），可将以下逻辑作为伪代码参考。

---

## 目录

1. [拾取系统（Pickup）](#一拾取系统pickup)
2. [乘坐/驾驶系统（Ride / Drive）](#二乘坐驾驶系统ride--drive)
3. [按钮触发器（Button Trigger）](#三按钮触发器button-trigger)
4. [玩家移动控制（Motion / Player Controller）](#四玩家移动控制motion--player-controller)
5. [交互系统总线（Interaction Manager）](#五交互系统总线interaction-manager)
6. [名场面模式决策节点](#六名场面模式决策节点)

---

## 一、拾取系统（Pickup）

### 功能说明
玩家靠近道具时自动或手动拾取，获得效果（如加速、加力、恢复能量）。

### Cocos Creator TypeScript 脚本

```typescript
import { _decorator, Component, Collider, ITriggerEvent, Node, Vec3 } from 'cc';
const { ccclass, property } = _decorator;

/**
 * 可拾取道具
 */
@ccclass('PickupItem')
export class PickupItem extends Component {
    @property({ type: String })
    itemType: string = 'speed'; // speed / power / energy

    @property({ type: Number })
    value: number = 1.0;

    start() {
        const collider = this.getComponent(Collider);
        if (collider) {
            collider.on('onTriggerEnter', this.onTriggerEnter, this);
        }
    }

    onTriggerEnter(event: ITriggerEvent) {
        const other = event.otherCollider.node;
        const player = other.getComponent(PlayerController);
        if (player) {
            player.applyPickup(this.itemType, this.value);
            this.node.destroy(); // 拾取后消失
        }
    }
}

/**
 * 玩家控制器中的拾取处理
 */
@ccclass('PlayerController')
export class PlayerController extends Component {
    speed: number = 5;
    power: number = 1;
    energy: number = 100;

    applyPickup(type: string, value: number) {
        switch (type) {
            case 'speed':
                this.speed += value;
                console.log('速度提升！');
                break;
            case 'power':
                this.power += value;
                console.log('力量提升！');
                break;
            case 'energy':
                this.energy = Math.min(100, this.energy + value);
                console.log('能量恢复！');
                break;
        }
    }
}
```

### 造世界自然语言描述

```
创建一个可拾取道具：
1. 道具类型为速度提升
2. 玩家靠近后自动拾取
3. 拾取后玩家移动速度增加 2 点
4. 道具消失并播放光效
```

---

## 二、乘坐/驾驶系统（Ride / Drive）

### 功能说明
玩家靠近载具时，可以选择乘坐或驾驶。驾驶时玩家控制载具移动，下车时玩家回到地面。

### Cocos Creator TypeScript 脚本

```typescript
import { _decorator, Component, Node, Vec3, input, Input, EventKeyboard, KeyCode } from 'cc';
const { ccclass, property } = _decorator;

/**
 * 可驾驶载具
 */
@ccclass('Vehicle')
export class Vehicle extends Component {
    @property({ type: Node })
    driverSeat: Node = null; // 驾驶位节点

    private driver: Node = null;
    private isOccupied: boolean = false;

    enter(player: Node) {
        if (this.isOccupied) return;
        this.driver = player;
        this.isOccupied = true;
        player.setParent(this.driverSeat);
        player.setPosition(Vec3.ZERO);
        console.log('玩家进入载具');
    }

    exit() {
        if (!this.isOccupied || !this.driver) return;
        this.driver.setParent(this.node.parent);
        this.driver.setWorldPosition(this.node.worldPosition.clone().add(new Vec3(2, 0, 0)));
        this.driver = null;
        this.isOccupied = false;
        console.log('玩家离开载具');
    }

    drive(direction: Vec3, deltaTime: number) {
        if (!this.isOccupied) return;
        const speed = 8;
        this.node.translate(direction.multiplyScalar(speed * deltaTime));
    }
}

/**
 * 玩家与载具交互
 */
@ccclass('VehicleInteraction')
export class VehicleInteraction extends Component {
    private nearbyVehicle: Vehicle = null;
    private currentVehicle: Vehicle = null;

    update(dt: number) {
        // 检测附近载具（可用射线检测或碰撞体触发器）
    }

    onTriggerEnter(vehicle: Vehicle) {
        this.nearbyVehicle = vehicle;
        console.log('按 E 进入载具');
    }

    onTriggerExit() {
        this.nearbyVehicle = null;
    }

    toggleVehicle() {
        if (this.currentVehicle) {
            this.currentVehicle.exit();
            this.currentVehicle = null;
        } else if (this.nearbyVehicle) {
            this.currentVehicle = this.nearbyVehicle;
            this.currentVehicle.enter(this.node);
        }
    }
}
```

### 造世界自然语言描述

```
创建一个可驾驶的观光车：
1. 玩家靠近后显示"按E驾驶"
2. 按下交互键后玩家坐到车上
3. 玩家用摇杆控制车辆移动
4. 再次按下交互键玩家下车
5. 车辆只在非比赛场景使用
```

---

## 三、按钮触发器（Button Trigger）

### 功能说明
玩家点击屏幕按钮或触发场景中的按钮，执行特定事件（如开门、启动机关、切换场景）。

### Cocos Creator TypeScript 脚本

```typescript
import { _decorator, Component, EventHandler, Button } from 'cc';
const { ccclass, property } = _decorator;

/**
 * 通用按钮触发器
 */
@ccclass('ButtonTrigger')
export class ButtonTrigger extends Component {
    @property({ type: EventHandler })
    onClickEvents: EventHandler[] = [];

    @property({ type: String })
    buttonId: string = 'btn_start';

    start() {
        const button = this.getComponent(Button);
        if (button) {
            button.node.on(Button.EventType.CLICK, this.onClick, this);
        }
    }

    onClick() {
        console.log('按钮触发：' + this.buttonId);
        EventHandler.emitEvents(this.onClickEvents);
    }
}

/**
 * 可被按钮触发的事件示例
 */
@ccclass('TriggerActions')
export class TriggerActions extends Component {
    openGate() {
        console.log('门已打开');
        // 播放开门动画
    }

    switchScene(sceneName: string) {
        console.log('切换场景到：' + sceneName);
        // 场景切换逻辑
    }

    showDecisionPanel() {
        console.log('显示决策面板');
        // 名场面模式用
    }
}
```

### 3D 场景按钮触发器

```typescript
import { _decorator, Component, Collider, ITriggerEvent } from 'cc';
const { ccclass, property } = _decorator;

@ccclass('SceneButton')
export class SceneButton extends Component {
    @property({ type: String })
    eventName: string = 'open_door';

    start() {
        const collider = this.getComponent(Collider);
        if (collider) {
            collider.on('onTriggerEnter', this.onPlayerStep, this);
        }
    }

    onPlayerStep(event: ITriggerEvent) {
        const other = event.otherCollider.node;
        if (other.name === 'Player') {
            console.log('玩家踩到按钮，触发事件：' + this.eventName);
            // 发送全局事件或调用目标对象方法
        }
    }
}
```

### 造世界自然语言描述

```
创建一个场景按钮：
1. 玩家走到按钮上时触发
2. 触发后打开球门旁边的庆祝大门
3. 播放开门动画和音效
4. 按钮按下后变色，3 秒后恢复
```

---

## 四、玩家移动控制（Motion / Player Controller）

### 功能说明
虚拟摇杆控制角色移动，支持奔跑、转向、踢球动作状态机。

### Cocos Creator TypeScript 脚本

```typescript
import { _decorator, Component, Vec3, input, Input, EventTouch, Vec2, animation } from 'cc';
const { ccclass, property } = _decorator;

@ccclass('PlayerController')
export class PlayerController extends Component {
    @property({ type: Number })
    moveSpeed: number = 5;

    @property({ type: Number })
    rotationSpeed: number = 10;

    private joystickDir: Vec3 = new Vec3(0, 0, 0);
    private isMoving: boolean = false;
    private animator: animation.AnimationController = null;

    start() {
        this.animator = this.getComponent(animation.AnimationController);
        input.on(Input.EventType.TOUCH_MOVE, this.onJoystickMove, this);
        input.on(Input.EventType.TOUCH_END, this.onJoystickEnd, this);
    }

    onJoystickMove(event: EventTouch) {
        const touch = event.touch;
        const delta = touch.getDelta();
        this.joystickDir.set(delta.x, 0, -delta.y);
        this.joystickDir.normalize();
        this.isMoving = true;

        if (this.animator) {
            this.animator.setValue('isRunning', true);
        }
    }

    onJoystickEnd() {
        this.joystickDir.set(0, 0, 0);
        this.isMoving = false;

        if (this.animator) {
            this.animator.setValue('isRunning', false);
        }
    }

    update(deltaTime: number) {
        if (!this.isMoving) return;

        // 移动
        const moveAmount = this.joystickDir.clone().multiplyScalar(this.moveSpeed * deltaTime);
        this.node.translate(moveAmount);

        // 转向
        if (this.joystickDir.length() > 0.1) {
            const targetRotation = Math.atan2(this.joystickDir.x, this.joystickDir.z) * (180 / Math.PI);
            const currentRotation = this.node.eulerAngles.y;
            const newRotation = this.lerpAngle(currentRotation, targetRotation, this.rotationSpeed * deltaTime);
            this.node.setRotationFromEuler(0, newRotation, 0);
        }
    }

    lerpAngle(a: number, b: number, t: number): number {
        let diff = b - a;
        while (diff < -180) diff += 360;
        while (diff > 180) diff -= 360;
        return a + diff * t;
    }
}
```

### 造世界自然语言描述

```
给玩家角色添加移动控制：
1. 左下角虚拟摇杆控制角色移动
2. 角色朝向移动方向
3. 移动时播放奔跑动画
4. 停止时播放待机动画
5. 移动速度为每秒 5 米
```

---

## 五、交互系统总线（Interaction Manager）

### 功能说明
统一管理玩家与场景中各种交互对象的距离检测和提示显示。

### Cocos Creator TypeScript 脚本

```typescript
import { _decorator, Component, Node, Vec3, director } from 'cc';
const { ccclass, property } = _decorator;

interface Interactable {
    node: Node;
    radius: number;
    prompt: string;
    onInteract: () => void;
}

@ccclass('InteractionManager')
export class InteractionManager extends Component {
    @property({ type: Node })
    player: Node = null;

    @property({ type: Node })
    promptUI: Node = null;

    private interactables: Interactable[] = [];
    private currentNearest: Interactable = null;

    register(interactable: Interactable) {
        this.interactables.push(interactable);
    }

    update(deltaTime: number) {
        if (!this.player) return;

        let nearest: Interactable = null;
        let minDistance = Infinity;

        const playerPos = this.player.worldPosition;

        for (const item of this.interactables) {
            const distance = Vec3.distance(playerPos, item.node.worldPosition);
            if (distance < item.radius && distance < minDistance) {
                minDistance = distance;
                nearest = item;
            }
        }

        if (nearest !== this.currentNearest) {
            this.currentNearest = nearest;
            if (this.promptUI) {
                this.promptUI.active = !!nearest;
                // 更新提示文字：nearest?.prompt
            }
        }
    }

    onInteractButtonPressed() {
        if (this.currentNearest) {
            this.currentNearest.onInteract();
        }
    }
}
```

---

## 六、名场面模式决策节点

### 功能说明
在名场面模式中，到达关键位置时暂停游戏，显示选择 UI，玩家选择后恢复游戏并执行对应分支。

### Cocos Creator TypeScript 脚本

```typescript
import { _decorator, Component, Node, Vec3, Collider, ITriggerEvent } from 'cc';
const { ccclass, property } = _decorator;

@ccclass('DecisionPoint')
export class DecisionPoint extends Component {
    @property({ type: String })
    decisionText: string = '马拉多纳拿球，你要怎么做？';

    @property({ type: [String] })
    options: string[] = ['自己带球突破', '传给队友', '长传转移'];

    @property({ type: Node })
    decisionPanel: Node = null;

    private isTriggered = false;

    start() {
        const collider = this.getComponent(Collider);
        if (collider) {
            collider.on('onTriggerEnter', this.onPlayerEnter, this);
        }
    }

    onPlayerEnter(event: ITriggerEvent) {
        if (this.isTriggered) return;
        this.isTriggered = true;

        // 暂停游戏
        director.pause();

        // 显示决策面板
        if (this.decisionPanel) {
            this.decisionPanel.active = true;
            // 设置问题和选项
        }
    }

    onOptionSelected(index: number) {
        this.decisionPanel.active = false;
        director.resume();

        // 根据选择触发不同事件
        switch (index) {
            case 0:
                console.log('选择自己带球');
                // 触发带球路线的事件
                break;
            case 1:
                console.log('选择传球');
                // 触发传球路线的事件
                break;
            case 2:
                console.log('选择长传');
                // 触发长传路线的事件
                break;
        }
    }
}
```

### 造世界自然语言描述

```
在名场面模式中添加决策节点：
1. 当玩家带球进入指定区域时暂停比赛
2. 屏幕中央显示问题和 3 个选择按钮
3. 玩家选择后恢复比赛
4. 根据选择触发不同的后续剧情
5. 每个选择对应不同的成功概率和结局动画
```

---

## 七、常用脚本组合示例

### 足球射门脚本

```typescript
import { _decorator, Component, RigidBody, Vec3 } from 'cc';
const { ccclass, property } = _decorator;

@ccclass('Football')
export class Football extends Component {
    private rigidBody: RigidBody = null;

    start() {
        this.rigidBody = this.getComponent(RigidBody);
    }

    kick(direction: Vec3, power: number) {
        if (!this.rigidBody) return;
        const impulse = direction.normalize().multiplyScalar(power);
        this.rigidBody.applyImpulse(impulse);
    }
}
```

### 进球检测脚本

```typescript
import { _decorator, Component, Collider, ITriggerEvent } from 'cc';
const { ccclass, property } = _decorator;

@ccclass('GoalDetector')
export class GoalDetector extends Component {
    @property({ type: String })
    teamSide: string = 'teamA'; // 哪一方的球门

    start() {
        const collider = this.getComponent(Collider);
        if (collider) {
            collider.on('onTriggerEnter', this.onBallEnter, this);
        }
    }

    onBallEnter(event: ITriggerEvent) {
        if (event.otherCollider.node.name === 'Football') {
            console.log('球进啦！' + this.teamSide);
            // 通知 GameManager 加分
        }
    }
}
```

---

## 八、造世界编辑器适配建议

如果造世界编辑器使用可视化脚本或自然语言：

1. **拾取**：用触发器 + 变量修改
2. **驾驶**：用父级绑定 + 输入切换
3. **按钮**：用点击事件 + 对象激活/禁用
4. **移动**：用摇杆输入 + 角色移动节点
5. **决策节点**：用触发器 + UI 面板 + 分支逻辑

可将以上 TypeScript 脚本作为**逻辑参考**，在造世界中用对应方式实现。
