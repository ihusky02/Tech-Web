import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    id: updatePage

    property string activeChannel: "stable"
    property string activeRepo: "ihusky02/Tech-Web"
    property string engineLogText: ""
    property bool showEngineLog: false

    function refreshChannel() {
        appWindow.callBackend("get_update_channel", [], function(res) {
            if (res && res.channel) {
                updatePage.activeChannel = res.channel
                updatePage.activeRepo = res.repo || "ihusky02/Tech-Web"
                channelCombo.currentIndex = (res.channel === "alpha") ? 1 : 0
            }
        })
    }

    function switchChannel(ch) {
        appWindow.callBackend("set_update_channel", [ch], function(res) {
            if (res && res.channel) {
                updatePage.activeChannel = res.channel
                updatePage.activeRepo = res.repo
                appWindow.updateAvailable = false
                appWindow.latestNotes = ""
                appWindow.latestDownloadUrl = ""
                appWindow.updateStatusText = ""
                appWindow.checkForUpdates(true)
            }
        })
    }

    function loadEngineLog() {
        appWindow.callBackend("get_engine_log_tail", [35], function(txt) {
            updatePage.engineLogText = txt ? String(txt) : "(brak logów)"
            updatePage.showEngineLog = true
        })
    }

    Component.onCompleted: refreshChannel()

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: col.height + Theme.paddingLarge * 2

        Column {
            id: col
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: appWindow.tr("updates_and_about")
            }

            DetailItem {
                label: appWindow.tr("installed_version")
                value: "v" + appWindow.appVersion
            }

            DetailItem {
                label: appWindow.tr("github_repo")
                value: updatePage.activeRepo
            }

            ComboBox {
                id: channelCombo
                label: "Channel"
                currentIndex: updatePage.activeChannel === "alpha" ? 1 : 0
                menu: ContextMenu {
                    MenuItem {
                        text: "Stable (ihusky02/Tech-Web)"
                        onClicked: updatePage.switchChannel("stable")
                    }
                    MenuItem {
                        text: "Alpha (ihusky02/Tech-Web-alpha)"
                        onClicked: updatePage.switchChannel("alpha")
                    }
                }
            }

            DetailItem {
                label: appWindow.tr("license")
                value: "GPL-3.0-or-later"
            }

            SectionHeader {
                text: appWindow.tr("github_auto_update")
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                text: appWindow.updateStatusText.length > 0
                      ? appWindow.updateStatusText
                      : appWindow.tr("update_tap_hint")
                font.pixelSize: Theme.fontSizeSmall
                color: appWindow.updateAvailable ? "#00e5ff" : Theme.secondaryColor
                wrapMode: Text.Wrap
            }

            Label {
                visible: appWindow.latestNotes.length > 0
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                text: appWindow.latestNotes
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryHighlightColor
                wrapMode: Text.Wrap
            }

            BusyIndicator {
                visible: appWindow.updateChecking || appWindow.updateInstalling
                running: appWindow.updateChecking || appWindow.updateInstalling
                anchors.horizontalCenter: parent.horizontalCenter
                size: BusyIndicatorSize.Medium
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                enabled: !appWindow.updateChecking && !appWindow.updateInstalling
                text: appWindow.tr("check_for_updates")
                onClicked: appWindow.checkForUpdates(true)
            }

            Button {
                visible: appWindow.updateAvailable && appWindow.latestDownloadUrl.length > 0
                anchors.horizontalCenter: parent.horizontalCenter
                enabled: !appWindow.updateInstalling
                text: appWindow.trFmt("download_and_install", { ver: appWindow.latestVersion })
                onClicked: appWindow.installLatestUpdate()
            }

            Button {
                visible: appWindow.updateInstalledNeedsRestart
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Uruchom ponownie Tech-Web"
                onClicked: {
                    appWindow.callBackend("restart_browser_after_update", [], function() {
                        Qt.quit()
                    })
                }
            }

            SectionHeader {
                text: "Diagnostyka silnika"
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: updatePage.showEngineLog ? "Odśwież log silnika" : "Pokaż ostatni log silnika"
                onClicked: updatePage.loadEngineLog()
            }

            Label {
                visible: updatePage.showEngineLog
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                text: updatePage.engineLogText
                font.pixelSize: Theme.fontSizeTiny
                font.family: "monospace"
                color: Theme.secondaryColor
                wrapMode: Text.WrapAnywhere
            }
        }

        VerticalScrollDecorator {}
    }
}
