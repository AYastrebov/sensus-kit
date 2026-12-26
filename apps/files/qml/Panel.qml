// SPDX-License-Identifier: MIT
// Something that has to be answered first: it covers the page and takes its touches.
import QtQuick 2.0

Rectangle {
    id: panel
    property string title
    property string body
    default property alias buttons: row.data
    property real part: -1                  // 0 to 1: a bar

    anchors.fill: parent
    color: "#e0101010"
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent
        width: parent.width - 60
        height: inside.height + 56
        radius: 14
        color: "#2a2a2a"
        Column {
            id: inside
            x: 32; y: 28
            width: parent.width - 64
            spacing: 18
            Text { width: parent.width; text: panel.title; textFormat: Text.PlainText; color: "#ffffff"; font.pixelSize: 34; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight }
            Text { width: parent.width; text: panel.body; visible: text !== ""; textFormat: Text.PlainText; color: "#c0c0c0"; font.pixelSize: 26; wrapMode: Text.Wrap; maximumLineCount: 5; elide: Text.ElideRight }
            Rectangle {
                width: parent.width; height: 12; radius: 6
                visible: panel.part >= 0
                color: "#484848"
                Rectangle { width: parent.width * Math.max(0, Math.min(1, panel.part)); height: 12; radius: 6; color: "#ff7800" }
            }
            Row { id: row; anchors.right: parent.right; spacing: 20 }
        }
    }
}
