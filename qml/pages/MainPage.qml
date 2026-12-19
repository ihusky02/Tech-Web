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
        anchors.fill: parent
        contentHeight: contentCol.height + Theme.paddingLarge * 2

        PullDownMenu {
            MenuItem {
                text: appWindow.updateAvailable
                      ? appWindow.trFmt("update_available_menu", { ver: appWindow.latestVersion })
                      : appWindow.tr("updates_and_about")
                onClicked: pageStack.push(appWindow.pageUrl("pages/UpdatePage.qml"))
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

            // Address / Search Omnibox
            Row {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                spacing: Theme.paddingSmall

                TextField {
                    id: urlField
                    width: parent.width - goBtn.width - Theme.paddingSmall
                    placeholderText: appWindow.tr("address_placeholder")
                    labelVisible: false
                    inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhUrlCharactersOnly
                    EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                    EnterKey.onClicked: mainPage.openEnteredUrl()
                }

                IconButton {
                    id: goBtn
                    anchors.verticalCenter: urlField.verticalCenter
                    icon.source: "image://theme/icon-m-forward"
                    onClicked: mainPage.openEnteredUrl()
                }
            }

            // Engine & GPU Status Card
            Rectangle {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                height: statusCol.height + Theme.paddingMedium * 2
                radius: Theme.paddingMedium
                color: Theme.rgba(Theme.highlightBackgroundColor, appWindow.engineInstalled ? 0.14 : 0.24)
                border.width: 1
                border.color: appWindow.engineInstalled ? Theme.rgba("#00e5ff", 0.4) : Theme.rgba(Theme.highlightColor, 0.5)

                Column {
                    id: statusCol
                    anchors {
                        left: parent.left
                        right: parent.right
                        verticalCenter: parent.verticalCenter
                        leftMargin: Theme.paddingMedium
                        rightMargin: Theme.paddingMedium
                    }
                    spacing: Theme.paddingSmall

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
                              + " (" + (appWindow.hwProfile.scaleFactor || 2.5) + "x)"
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

            SectionHeader {
                text: appWindow.tr("webapps_section")
            }

            // Pinned WebApps Cards (YouTube Music, YouTube, GitHub, etc.)
            Grid {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                columns: 2
                spacing: Theme.paddingMedium

                Repeater {
                    model: mainPage.webapps
                    delegate: BackgroundItem {
                        width: (parent.width - Theme.paddingMedium) / 2
                        height: Theme.itemSizeLarge
                        enabled: true

                        onClicked: appWindow.launchBrowserOrApp(modelData.url, modelData.id, modelData.name, modelData.ua)

                        Rectangle {
                            anchors.fill: parent
                            radius: Theme.paddingSmall * 1.4
                            color: parent.highlighted
                                   ? Theme.rgba(Theme.highlightBackgroundColor, 0.32)
                                   : Theme.rgba(Theme.secondaryHighlightColor, 0.12)
                            border.width: 1
                            border.color: Theme.rgba(modelData.accent || "#00e5ff", 0.45)

                            Row {
                                anchors {
                                    fill: parent
                                    margins: Theme.paddingMedium
                                }
                                spacing: Theme.paddingMedium

                                Rectangle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: Theme.iconSizeMedium
                                    height: Theme.iconSizeMedium
                                    radius: Theme.paddingSmall
                                    color: Theme.rgba(modelData.accent || "#00e5ff", 0.25)

                                    Label {
                                        anchors.centerIn: parent
                                        text: modelData.badge || "</>"
                                        font.pixelSize: Theme.fontSizeSmall
                                        font.bold: true
                                        color: modelData.accent || "#00e5ff"
                                    }
                                }

                                Column {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width - Theme.iconSizeMedium - Theme.paddingMedium

                                    Label {
                                        width: parent.width
                                        text: modelData.name || ""
                                        font.pixelSize: Theme.fontSizeSmall
                                        font.bold: true
                                        color: Theme.primaryColor
                                        truncationMode: TruncationMode.Fade
                                    }

                                    Label {
                                        width: parent.width
                                        text: (modelData.category || "PWA") + " • " + (modelData.ua || "mobile")
                                        font.pixelSize: Theme.fontSizeTiny
                                        color: Theme.secondaryColor
                                        truncationMode: TruncationMode.Fade
                                    }
                                }
                            }
                        }
                    }
                }
            }

            SectionHeader {
                text: appWindow.tr("bookmarks_section")
            }

            Repeater {
                model: mainPage.bookmarks
                delegate: BackgroundItem {
                    width: parent.width
                    height: Theme.itemSizeSmall + Theme.paddingSmall

                    onClicked: appWindow.launchBrowserOrApp(modelData.url, "", modelData.title, "")

                    Column {
                        anchors {
                            left: parent.left
                            right: parent.right
                            verticalCenter: parent.verticalCenter
                            leftMargin: Theme.horizontalPageMargin
                            rightMargin: Theme.horizontalPageMargin
                        }

                        Label {
                            width: parent.width
                            text: modelData.title || modelData.url
                            font.pixelSize: Theme.fontSizeSmall
                            color: parent.parent.highlighted ? Theme.highlightColor : Theme.primaryColor
                            truncationMode: TruncationMode.Fade
                        }

                        Label {
                            width: parent.width
                            text: modelData.url || ""
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.secondaryColor
                            truncationMode: TruncationMode.Fade
                        }
                    }
                }
            }
        }

        VerticalScrollDecorator {}
    }
}
