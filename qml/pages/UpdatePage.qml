import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    id: updatePage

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
                value: "ihusky02/Tech-Web"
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
        }

        VerticalScrollDecorator {}
    }
}
