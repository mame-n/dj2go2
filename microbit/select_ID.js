input.onButtonPressed(Button.A, function () {
    tankID += 1
    if (tankID > 4) {
        tankID = 1
    }
    basic.showNumber(tankID)
})
