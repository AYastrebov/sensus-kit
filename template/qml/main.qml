// SPDX-License-Identifier: MIT
// @NAME@. The unit has Qt 5.1: QtQuick 2.0 and ES5 JavaScript only, no QtQuick.Controls.
// The window covers the whole screen and is see-through; the kit's host/tile.cpp says which part of it is ours.
// How it looks: kit/docs/design.md.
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
    property int banner: 0                  // the height above the place where the unit takes the touches: room for a title
    property int full: 0
    signal wantsFullScreen()

    // The app's own. What the page tells the program is a signal named in host/page.def; what the program tells the page is a property.
    signal counted(int number)
    property int back: 0                    // what the program had kept, given back at the start
    onBackChanged: if (back > 0) count = back
    property int count: 0

    Rectangle {
        x: root.placeX; y: root.placeY - root.banner
        width: root.placeWidth; height: root.banner
        visible: root.banner > 0
        // as the unit's own tiles: fine lines under a light edge
        gradient: Gradient { GradientStop { position: 0; color: "#1b1b1b" } GradientStop { position: 0.6; color: "#0a0a0a" } }
        Image { anchors.fill: parent; source: "pics/shade.png"; fillMode: Image.Tile }
        Rectangle { width: parent.width; height: 1; color: "#3d3d3d" }
        Image { id: logo; x: 32; anchors.verticalCenter: parent.verticalCenter; source: "logo.png" }
        Text {
            anchors.left: logo.right; anchors.leftMargin: 26; anchors.verticalCenter: logo.verticalCenter
            text: "@NAME@"; color: "#ffffff"; font.pixelSize: 36
        }
    }

    Rectangle {
        x: root.placeX; y: root.placeY
        width: root.placeWidth; height: root.placeHeight
        color: "#000000"
        clip: true
        Image { anchors.fill: parent; source: "pics/lines.png"; fillMode: Image.Tile; smooth: false }

        Text {
            id: number
            objectName: "number"
            anchors.horizontalCenter: parent.horizontalCenter
            y: root.full ? 120 : 14
            text: root.count
            color: "#ffffff"
            font.pixelSize: 130
        }
        Button {
            objectName: "more"
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(number.y + number.height + 14)            // whole numbers, or the fine lines blur
            width: 300; height: 110
            pixels: 40
            label: "Count"
            onTapped: { root.count += 1; root.counted(root.count) }
        }
        Button {
            objectName: "fullScreen"
            x: parent.width - width - 24; y: parent.height - height - 16
            width: 84
            visible: !root.full
            picture: "pics/full.png"
            onTapped: root.wantsFullScreen()
        }
    }
}
