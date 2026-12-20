// SPDX-License-Identifier: GPL-3.0-or-later
// techweb-compositor.qml - Lightweight Qt 5.15 Wayland XdgShell host for Chromium on Sailfish OS Lipstick
import QtQuick 2.12
import QtQuick.Window 2.12
import QtWayland.Compositor 1.3

WaylandCompositor {
    id: compositor

    socketName: "wayland-techweb"

    WaylandOutput {
        id: output
        compositor: compositor
        sizeFollowsWindow: true

        window: Window {
            id: hostWin
            width: Screen.width > 0 ? Screen.width : 1080
            height: Screen.height > 0 ? Screen.height : 2340
            visible: true
            color: "#0b1220"
            title: "Tech-Web"

            Item {
                id: surfaceContainer
                anchors.fill: parent
            }

            Rectangle {
                id: splashOverlay
                anchors.fill: parent
                color: "#0b1220"
                visible: surfaceContainer.children.length === 0

                Column {
                    anchors.centerIn: parent
                    spacing: 16

                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "</>"
                        color: "#00e5ff"
                        font.pixelSize: 64
                        font.bold: true
                    }

                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Tech-Web"
                        color: "#e6f1ff"
                        font.pixelSize: 28
                        font.bold: true
                    }

                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Starting Chromium Ozone-Wayland engine..."
                        color: "#8ba3c7"
                        font.pixelSize: 18
                    }
                }
            }
        }
    }

    Component {
        id: chromeComponent

        ShellSurfaceItem {
            id: shellItem
            anchors.fill: parent
            touchEventsEnabled: true
            focusOnClick: true

            onSurfaceDestroyed: {
                destroy()
                if (surfaceContainer.children.length <= 1) {
                    Qt.quit()
                }
            }
        }
    }

    XdgShell {
        id: xdgShell

        onToplevelCreated: {
            var item = chromeComponent.createObject(surfaceContainer, {
                "shellSurface": xdgSurface
            })
            if (item) {
                item.forceActiveFocus()
            }
            var w = Math.max(360, hostWin.width)
            var h = Math.max(640, hostWin.height)
            toplevel.sendMaximized(Qt.size(w, h))
            toplevel.sendConfigure(Qt.size(w, h), [XdgToplevel.ActivatedState, XdgToplevel.MaximizedState])

            hostWin.widthChanged.connect(function() {
                if (toplevel) {
                    toplevel.sendConfigure(Qt.size(hostWin.width, hostWin.height), [XdgToplevel.ActivatedState, XdgToplevel.MaximizedState])
                }
            })
            hostWin.heightChanged.connect(function() {
                if (toplevel) {
                    toplevel.sendConfigure(Qt.size(hostWin.width, hostWin.height), [XdgToplevel.ActivatedState, XdgToplevel.MaximizedState])
                }
            })
        }

        onPopupCreated: {
            chromeComponent.createObject(surfaceContainer, {
                "shellSurface": xdgSurface
            })
        }
    }
}
