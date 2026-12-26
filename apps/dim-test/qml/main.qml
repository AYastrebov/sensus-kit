// SPDX-License-Identifier: MIT
// The unit has Qt 5.1: QtQuick 2.0 and ES5 JavaScript only. host/dim.h does the work.
import QtQuick 2.0

Item {
    id: root
    width: 768
    height: 1024

    // set by the host
    property int placeX: 0
    property int placeY: 0
    property int placeWidth: 0
    property int placeHeight: 0
    property int banner: 0
    property int full: 0
    property int step: 0
    property int frames: 0
    property int flips: 0
    property int before: 0
    property int after: 0
    property int remaining: 0
    property int result: 0                  // 1 runs, 2 done, 3 stopped, 4 failed
    signal wantsFullScreen()
    signal wantsStart()
    signal wantsStop()

    property bool running: result === 1
    property variant steps: ["", "loading GraphicsLib", "asking for the surface", "watching the navigation", "EGL display", "EGL config", "EGL context",
                             "EGL surface", "making it current", "switching the layer on", "drawing", "wiping", "watching the navigation again"]
    function title() {
        if (running) return step === 10 ? "Look at the driver display: " + remaining : "Step " + step + ": " + steps[step];
        if (result === 2) return "Done";
        if (result === 3) return "Stopped";
        if (result === 4) return "Failed at step " + step + ": " + steps[step];
        return "Ready";
    }

    Rectangle {
        x: root.placeX; y: root.placeY - root.banner
        width: root.placeWidth; height: root.banner
        visible: root.banner > 0
        color: "#181818"
        Text { x: 28; anchors.bottom: parent.bottom; anchors.bottomMargin: 20; text: "DIM Test"; color: "#ffffff"; font.pixelSize: 44 }
    }

    Rectangle {
        x: root.placeX; y: root.placeY
        width: root.placeWidth; height: root.placeHeight
        color: "#181818"
        clip: true

        Column {
            x: 28; y: 24
            width: parent.width - 56
            spacing: 20
            Text {
                objectName: "title"
                width: parent.width
                text: root.title()
                wrapMode: Text.WordWrap
                color: root.result === 4 ? "#ff6b6b" : "#ffffff"
                font.pixelSize: 36
            }
            Row {
                spacing: 32
                Button {
                    objectName: "startStop"
                    label: root.running ? "Stop" : "Start"
                    base: root.running ? "#a83232" : "#1f7f48"
                    onTapped: root.running ? root.wantsStop() : root.wantsStart()
                }
                Button {
                    objectName: "fullScreen"
                    visible: !root.full
                    label: "Full screen"
                    base: "#303030"
                    onTapped: root.wantsFullScreen()
                }
            }
            Text {
                objectName: "numbers"
                width: parent.width
                visible: root.result !== 0
                text: "Frames drawn: " + root.frames + ", seen on display: " + root.flips
                      + "\nNavigation's changes before: " + root.before + ", after: " + root.after
                color: "#c0c0c0"
                font.pixelSize: 28
            }
            Text {
                visible: root.full === 1
                width: parent.width
                wrapMode: Text.WordWrap
                color: "#a0a0a0"
                font.pixelSize: 28
                text: "Only while parked.\n\nStart draws a moving pattern on the driver display for ten seconds: a white frame, red top left, green top right, "
                      + "blue bottom left, yellow bottom right, an orange bar going back and forth. The navigation's map goes away meanwhile.\n\n"
                      + "Nothing seen? Settings, My Car, Displays, Driver display: choose the navigation, then try again.\n\n"
                      + "Closing the tile stops it. If anything odd stays on the display, restart the unit."
            }
        }
    }
}
