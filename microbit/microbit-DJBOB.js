function moveForward () {
    pins.digitalWritePin(DigitalPin.P13, 0)
    pins.digitalWritePin(DigitalPin.P14, 1)
    pins.digitalWritePin(DigitalPin.P15, 1)
    pins.digitalWritePin(DigitalPin.P16, 0)
    basic.pause(10)
    stopMovement()
}
function turnLeft (duration: number) {
    pins.digitalWritePin(DigitalPin.P13, 0)
    pins.digitalWritePin(DigitalPin.P14, 1)
    pins.digitalWritePin(DigitalPin.P15, 0)
    pins.digitalWritePin(DigitalPin.P16, 1)
    basic.pause(20)
    stopMovement()
}
function pattern01 () {
    for (let index = 0; index < 4; index++) {
        ArmLeft(90)
        ArmRight(30)
        turnLeft(1000)
        basic.showLeds(`
            . . . . .
            # . # . .
            . . . . .
            # . . . #
            . # # # .
            `)
        basic.pause(1000)
        ArmLeft(150)
        ArmRight(90)
        turnRight(1000)
        basic.showLeds(`
            . . . . .
            . . # . #
            . . . . .
            # . . . #
            . # # # .
            `)
        basic.pause(1000)
    }
}
function shakeRight () {
    servos.P1.setAngle(90)
    basic.pause(100)
    servos.P1.setAngle(30)
}
bluetooth.onBluetoothConnected(function () {
    basic.showIcon(IconNames.Yes)
})
bluetooth.onBluetoothDisconnected(function () {
    basic.showIcon(IconNames.No)
})
input.onButtonPressed(Button.A, function () {
    tankID += 1
    if (tankID > 4) {
        tankID = 1
    }
    basic.showNumber(tankID)
})
function shakeLeft () {
    servos.P2.setAngle(90)
    basic.pause(100)
    servos.P2.setAngle(30)
}
bluetooth.onUartDataReceived(serial.delimiters(Delimiters.NewLine), function () {
    // 末尾に \r が付いている場合は除去
    s = bluetooth.uartReadUntil(serial.delimiters(Delimiters.NewLine))
    // CSV を分割
    if (s.length > 0 && s.charAt(s.length - 1) == "\r") {
        s = s.substr(0, s.length - 1)
    }
    parts = s.split(",")
    if (parts.length >= 3) {
        st0 = parseInt(parts[0])
        st1 = parseInt(parts[1])
        v = parseInt(parts[2])
        // Dispatch per spec
        // 191,8,v  横スライダー
        if (st0 == 191 && st1 == 8) {
            if (v < 0 || v > 127) {
                stopMovement()
            } else if (v <= 50) {
                moveForward()
            } else if (v >= 77) {
                moveBackward()
            } else {
                // 50..77
                stopMovement()
            }
        }
        // 176,9,v  左縦スライダー
        if (st0 == 176 && st1 == 9) {
            ArmLeft(v)
        }
        // 177,9,v  右縦スライダー
        if (st0 == 177 && st1 == 9) {
            ArmRight(v)
        }
        // 176,6,1  左JOG
        if (st0 == 176 && st1 == 6 && v == 1) {
            if (tankID % 2 == 0) {
                turnRight(10)
            }
        }
        // 176,6,127  左JOG
        if (st0 == 176 && st1 == 6 && v == 127) {
            if (tankID % 2 == 0) {
                turnLeft(10)
            }
        }
        // 177,6,1  右JOG
        if (st0 == 177 && st1 == 6 && v == 1) {
            if (tankID % 2 != 0) {
                turnRight(10)
            }
        }
        // 177,7,127  右JOG（仕様に従う）
        if (st0 == 177 && st1 == 7 && v == 127) {
            if (tankID % 2 != 0) {
                turnLeft(10)
            }
        }
        // 148,n,127  左数字キー: tankIDがnならbanzai()
        if (st0 == 148 && v == 127) {
            if (st1 == tankID) {
                banzai()
            }
        }
        // 159,6,127  BROWSE Push -> 停止
        if (st0 == 159 && st1 == 6 && v == 127) {
            stopMovement()
        }
        // 予約されていない値が来た場合は停止
        stopMovement()
    }
})
function turnRight (duration: number) {
    pins.digitalWritePin(DigitalPin.P13, 1)
    pins.digitalWritePin(DigitalPin.P14, 0)
    pins.digitalWritePin(DigitalPin.P15, 1)
    pins.digitalWritePin(DigitalPin.P16, 0)
    basic.pause(20)
    stopMovement()
}
function banzai () {
    ArmLeft(150)
    ArmRight(150)
}
function ArmRight (数値: number) {
    servos.P1.setAngle(数値)
}
function stopMovement () {
    pins.digitalWritePin(DigitalPin.P13, 0)
    pins.digitalWritePin(DigitalPin.P14, 0)
    pins.digitalWritePin(DigitalPin.P15, 0)
    pins.digitalWritePin(DigitalPin.P16, 0)
}
input.onLogoEvent(TouchButtonEvent.Pressed, function () {
    ArmLeft(150)
    ArmRight(150)
})
function turrrrrrrrn () {
    turnRight(7000)
    basic.showIcon(IconNames.Heart)
}
function moveBackward () {
    pins.digitalWritePin(DigitalPin.P13, 1)
    pins.digitalWritePin(DigitalPin.P14, 0)
    pins.digitalWritePin(DigitalPin.P15, 0)
    pins.digitalWritePin(DigitalPin.P16, 1)
    basic.pause(10)
    stopMovement()
}
function ArmLeft (数値: number) {
    servos.P2.setAngle(数値)
}
let v = 0
let st1 = 0
let st0 = 0
let parts: string[] = []
let s = ""
let tankID = 0
bluetooth.startUartService()
basic.showIcon(IconNames.Heart)
tankID = 1
