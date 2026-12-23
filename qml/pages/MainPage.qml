import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    id: mainPage

    property var webapps: []
    property var bookmarks: []
    property string toastText: ""

    function reloadLists() {
        appWindow.callBackend("list_webapps", [], function(res) {
            if (res) mainPage.webapps = res
        })
        appWindow.callBackend("list_bookmarks", [], function(res) {
            if (res) mainPage.bookmarks = res
        })
    }

    function openEnteredUrl() {
        var txt = urlField.text.trim()
        if (txt.length === 0) txt = "https://duckduckgo.com"
        urlField.focus = false
        appWindow.launchBrowserOrApp(txt, "", "Tech-Web", "")
    }

    Timer {
        id: toastTimer
        interval: 3500
        onTriggered: mainPage.toastText = ""
    }

    Connections {
        target: appWindow
        onDataRefreshed: mainPage.reloadLists()
        onToastMessage: {
            mainPage.toastText = text
            toastTimer.restart()
        }
    }

    Component.onCompleted: reloadLists()
    onStatusChanged: {
        if (status === PageStatus.Active) reloadLists()
    }

    SilicaFlickable {
        id: mainFlick
        anchors {
            top: parent.top
            left: parent.left
            right: parent.right
            bottom: bottomThumbDock.top
        }
        contentHeight: contentCol.height + Theme.paddingLarge
        clip: true

        PullDownMenu {
            MenuItem {
                text: appWindow.updateAvailable
                      ? appWindow.trFmt("update_available_menu", { ver: appWindow.latestVersion })
                      : appWindow.tr("updates_and_about")
                onClicked: pageStack.push(appWindow.pageUrl("pages/UpdatePage.qml"))
            }
            MenuItem {
                text: appWindow.tr("power_menu")
                onClicked: pageStack.push(appWindow.pageUrl("pages/PowerPage.qml"))
            }
            MenuItem {
                text: appWindow.tr("perm_menu")
                onClicked: pageStack.push(appWindow.pageUrl("pages/PermissionsPage.qml"))
            }
            MenuItem {
                text: appWindow.tr("drm_menu")
                onClicked: pageStack.push(appWindow.pageUrl("pages/DrmPage.qml"))
            }
            MenuItem {
                text: appWindow.tr("graphics_profile")
                onClicked: pageStack.push(appWindow.pageUrl("pages/GraphicsProfilePage.qml"))
            }
            MenuItem {
                text: appWindow.tr("google_sync")
                onClicked: pageStack.push(appWindow.pageUrl("pages/SyncPage.qml"))
            }
            MenuItem {
                text: appWindow.tr("bookmarks_and_vault")
                onClicked: pageStack.push(appWindow.pageUrl("pages/BookmarksVaultPage.qml"))
            }
            MenuItem {
                text: appWindow.tr("manage_webapps")
                onClicked: pageStack.push(appWindow.pageUrl("pages/WebAppsPage.qml"))
            }
        }

        Column {
            id: contentCol
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: "Tech-Web"
                description: mainPage.toastText.length > 0
                             ? mainPage.toastText
                             : (appWindow.updateAvailable
                                ? appWindow.trFmt("update_banner", { ver: appWindow.latestVersion })
                                : appWindow.tr("app_subtitle"))
            }

            // Compact clickable Engine & Hardware Status Pill
            BackgroundItem {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                height: statusCol.height + Theme.paddingMedium * 2
                onClicked: {
                    if (!appWindow.engineInstalled && !appWindow.engineInstalling) {
                        appWindow.startEngineInstall(false)
                    } else {
                        pageStack.push(appWindow.pageUrl("pages/GraphicsProfilePage.qml"))
                    }
                }

                Rectangle {
                    anchors.fill: parent
                    radius: Theme.paddingMedium
                    color: parent.highlighted
                           ? Theme.rgba(Theme.highlightBackgroundColor, 0.28)
                           : Theme.rgba(Theme.highlightBackgroundColor, appWindow.engineInstalled ? 0.13 : 0.24)
                    border.width: 1
                    border.color: appWindow.engineInstalled ? Theme.rgba("#00e5ff", 0.45) : Theme.rgba(Theme.highlightColor, 0.6)

                    Column {
                        id: statusCol
                        anchors {
                            left: parent.left
                            right: parent.right
                            verticalCenter: parent.verticalCenter
                            leftMargin: Theme.paddingMedium
                            rightMargin: Theme.paddingMedium
                        }
                        spacing: Theme.paddingSmall / 2

                        Label {
                            width: parent.width
                            text: appWindow.engineInstalling
                                  ? appWindow.tr("engine_installing")
                                  : (appWindow.engineInstalled
                                     ? appWindow.trFmt("engine_ready", { ver: appWindow.engineVersion || "Chromium" })
                                     : appWindow.tr("engine_missing"))
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                            color: appWindow.engineInstalled ? "#00e5ff" : Theme.primaryColor
                            wrapMode: Text.Wrap
                        }

                        Label {
                            width: parent.width
                            text: (appWindow.hwProfile.gpuModel || "GPU") + " • "
                                  + (appWindow.hwProfile.effectiveMode || "auto") + " • "
                                  + (appWindow.hwProfile.screenWidth || 0) + "×" + (appWindow.hwProfile.screenHeight || 0)
                                  + " (" + (appWindow.hwProfile.scaleFactor || 3.0) + "x)"
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.secondaryColor
                            wrapMode: Text.Wrap
                        }

                        Label {
                            visible: appWindow.engineProgressText.length > 0
                            width: parent.width
                            text: appWindow.engineProgressText
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.highlightColor
                            wrapMode: Text.Wrap
                        }

                        Button {
                            visible: !appWindow.engineInstalled && !appWindow.engineInstalling
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: appWindow.tr("install_engine")
                            onClicked: appWindow.startEngineInstall(false)
                        }

                        BusyIndicator {
                            visible: appWindow.engineInstalling
                            running: appWindow.engineInstalling
                            anchors.horizontalCenter: parent.horizontalCenter
                            size: BusyIndicatorSize.Small
                        }
                    }
                }
            }

            SectionHeader {
                text: appWindow.tr("webapps_section")
            }

            // Large Touch-First WebApps Grid (YouTube Music, YouTube, GitHub, etc.)
            Grid {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                columns: 2
                spacing: Theme.paddingMedium

                Repeater {
                    model: mainPage.webapps
                    delegate: BackgroundItem {
                        width: (parent.width - Theme.paddingMedium) / 2
                        height: Theme.itemSizeExtraLarge
                        enabled: true

                        onClicked: appWindow.launchBrowserOrApp(modelData.url, modelData.id, modelData.name, modelData.ua)

                        Rectangle {
                            anchors.fill: parent
                            radius: Theme.paddingMedium
                            color: parent.highlighted
                                   ? Theme.rgba(modelData.accent || "#00e5ff", 0.28)
                                   : Theme.rgba(Theme.secondaryHighlightColor, 0.13)
                            border.width: 1
                            border.color: Theme.rgba(modelData.accent || "#00e5ff", 0.5)

                            Column {
                                anchors {
                                    fill: parent
                                    margins: Theme.paddingMedium
                                }
                                spacing: Theme.paddingSmall

                                Row {
                                    width: parent.width
                                    spacing: Theme.paddingSmall

                                    Rectangle {
                                        width: Theme.iconSizeMedium
                                        height: Theme.iconSizeMedium
                                        radius: Theme.paddingSmall * 1.2
                                        color: Theme.rgba(modelData.accent || "#00e5ff", 0.25)

                                        Label {
                                            anchors.centerIn: parent
                                            text: modelData.badge || "</>"
                                            font.pixelSize: Theme.fontSizeMedium
                                            font.bold: true
                                            color: modelData.accent || "#00e5ff"
                                        }
                                    }

                                    Label {
                                        width: parent.width - Theme.iconSizeMedium - Theme.paddingSmall
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.category || "PWA"
                                        font.pixelSize: Theme.fontSizeTiny
                                        color: Theme.secondaryColor
                                        horizontalAlignment: Text.AlignRight
                                        truncationMode: TruncationMode.Fade
                                    }
                                }

                                Label {
                                    width: parent.width
                                    text: modelData.name || ""
                                    font.pixelSize: Theme.fontSizeSmall
                                    font.bold: true
                                    color: Theme.primaryColor
                                    truncationMode: TruncationMode.Fade
                                }
                            }
                        }
                    }
                }
            }

            SectionHeader {
                text: appWindow.tr("bookmarks_section")
            }

            // Large Touch-Friendly Bookmark Cards
            Flow {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                spacing: Theme.paddingSmall

                Repeater {
                    model: mainPage.bookmarks
                    delegate: BackgroundItem {
                        width: Math.min(parent.width, bmCardLabel.implicitWidth + Theme.paddingLarge * 2)
                        height: Theme.itemSizeSmall

                        onClicked: appWindow.launchBrowserOrApp(modelData.url, "", modelData.title, "")

                        Rectangle {
                            anchors.fill: parent
                            radius: height / 2
                            color: parent.highlighted
                                   ? Theme.rgba("#00e5ff", 0.26)
                                   : Theme.rgba(Theme.highlightBackgroundColor, 0.14)
                            border.width: 1
                            border.color: Theme.rgba(Theme.highlightColor, 0.3)

                            Label {
                                id: bmCardLabel
                                anchors.centerIn: parent
                                text: modelData.title || modelData.url
                                font.pixelSize: Theme.fontSizeSmall
                                color: Theme.primaryColor
                            }
                        }
                    }
                }
            }
        }

        VerticalScrollDecorator {}
    }

    // Bottom Thumb Dock: One-Handed Quick Tools + Address/Search Omnibox right at the bottom edge!
    Rectangle {
        id: bottomThumbDock
        anchors {
            left: parent.left
            right: parent.right
            bottom: parent.bottom
        }
        height: dockCol.height + Theme.paddingMedium * 2
        color: Theme.rgba(Theme.overlayBackgroundColor, 0.92)

        Rectangle {
            anchors {
                top: parent.top
                left: parent.left
                right: parent.right
            }
            height: 2
            color: Theme.rgba("#00e5ff", 0.35)
        }

        Column {
            id: dockCol
            anchors {
                left: parent.left
                right: parent.right
                verticalCenter: parent.verticalCenter
                leftMargin: Theme.horizontalPageMargin
                rightMargin: Theme.horizontalPageMargin
            }
            spacing: Theme.paddingSmall

            // Quick One-Handed Navigation Chips
            Row {
                width: parent.width
                spacing: Theme.paddingSmall

                BackgroundItem {
                    width: (parent.width - Theme.paddingSmall * 3) / 4
                    height: Theme.itemSizeExtraSmall
                    onClicked: pageStack.push(appWindow.pageUrl("pages/WebAppsPage.qml"))
                    Rectangle {
                        anchors.fill: parent
                        radius: Theme.paddingSmall
                        color: parent.highlighted ? Theme.rgba("#00e5ff", 0.28) : Theme.rgba(Theme.highlightBackgroundColor, 0.14)
                        Label {
                            anchors.centerIn: parent
                            text: "Apps"
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.primaryColor
                        }
                    }
                }

                BackgroundItem {
                    width: (parent.width - Theme.paddingSmall * 3) / 4
                    height: Theme.itemSizeExtraSmall
                    onClicked: pageStack.push(appWindow.pageUrl("pages/BookmarksVaultPage.qml"))
                    Rectangle {
                        anchors.fill: parent
                        radius: Theme.paddingSmall
                        color: parent.highlighted ? Theme.rgba("#00e5ff", 0.28) : Theme.rgba(Theme.highlightBackgroundColor, 0.14)
                        Label {
                            anchors.centerIn: parent
                            text: "Sejf"
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.primaryColor
                        }
                    }
                }

                BackgroundItem {
                    width: (parent.width - Theme.paddingSmall * 3) / 4
                    height: Theme.itemSizeExtraSmall
                    onClicked: pageStack.push(appWindow.pageUrl("pages/SyncPage.qml"))
                    Rectangle {
                        anchors.fill: parent
                        radius: Theme.paddingSmall
                        color: parent.highlighted ? Theme.rgba("#00e5ff", 0.28) : Theme.rgba(Theme.highlightBackgroundColor, 0.14)
                        Label {
                            anchors.centerIn: parent
                            text: "Sync"
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.primaryColor
                        }
                    }
                }

                BackgroundItem {
                    width: (parent.width - Theme.paddingSmall * 3) / 4
                    height: Theme.itemSizeExtraSmall
                    onClicked: pageStack.push(appWindow.pageUrl("pages/UpdatePage.qml"))
                    Rectangle {
                        anchors.fill: parent
                        radius: Theme.paddingSmall
                        color: parent.highlighted ? Theme.rgba("#00e5ff", 0.28) : Theme.rgba(Theme.highlightBackgroundColor, 0.14)
                        Label {
                            anchors.centerIn: parent
                            text: appWindow.updateAvailable ? "Update!" : "Info"
                            font.pixelSize: Theme.fontSizeExtraSmall
                            font.bold: appWindow.updateAvailable
                            color: appWindow.updateAvailable ? "#00e5ff" : Theme.primaryColor
                        }
                    }
                }
            }

            // Bottom-Anchored Thumb Omnibox
            Rectangle {
                width: parent.width
                height: Theme.itemSizeMedium
                radius: height / 2
                color: Theme.rgba(Theme.highlightBackgroundColor, 0.2)
                border.width: 1
                border.color: urlField.activeFocus ? "#00e5ff" : Theme.rgba(Theme.highlightColor, 0.35)

                TextField {
                    id: urlField
                    anchors {
                        left: parent.left
                        right: goPillBtn.left
                        verticalCenter: parent.verticalCenter
                        leftMargin: Theme.paddingSmall
                    }
                    placeholderText: appWindow.tr("address_placeholder")
                    labelVisible: false
                    background: null
                    inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhUrlCharactersOnly
                    EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                    EnterKey.onClicked: mainPage.openEnteredUrl()
                }

                BackgroundItem {
                    id: goPillBtn
                    anchors {
                        right: parent.right
                        rightMargin: Theme.paddingSmall / 2
                        verticalCenter: parent.verticalCenter
                    }
                    width: Theme.itemSizeMedium * 1.15
                    height: parent.height - Theme.paddingSmall
                    onClicked: mainPage.openEnteredUrl()

                    Rectangle {
                        anchors.fill: parent
                        radius: height / 2
                        color: parent.highlighted ? "#00b5d4" : "#00e5ff"

                        Label {
                            anchors.centerIn: parent
                            text: "→"
                            font.pixelSize: Theme.fontSizeLarge
                            font.bold: true
                            color: "#06111f"
                        }
                    }
                }
            }
        }
    }
}
