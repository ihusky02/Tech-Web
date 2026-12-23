import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    id: powerPage

    property bool wdInstalled: false
    property string wdState: "UNKNOWN"
    property int wdProcs: 0
    property real wdPssMb: 0
    property bool busy: false
    property string banner: ""

    function refreshPower() {
        appWindow.callBackend("get_waydroid_power_info", [], function(res) {
            if (res && res.ok) {
                powerPage.wdInstalled = !!res.installed
                powerPage.wdState = String(res.state || "STOPPED")
                powerPage.wdProcs = Number(res.procs) || 0
                powerPage.wdPssMb = Number(res.pssMb) || 0
            }
        })
    }

    function runAction(act) {
        if (busy) return
        busy = true
        banner = appWindow.tr("power_working")
        appWindow.callBackend("control_waydroid_power", [act], function(res) {
            powerPage.busy = false
            if (res && res.info) {
                powerPage.wdInstalled = !!res.info.installed
                powerPage.wdState = String(res.info.state || "STOPPED")
                powerPage.wdProcs = Number(res.info.procs) || 0
                powerPage.wdPssMb = Number(res.info.pssMb) || 0
            } else {
                powerPage.refreshPower()
            }
            if (res && res.ok) {
                powerPage.banner = appWindow.trFmt("power_wd_state_toast", { state: powerPage.wdState })
            } else {
                powerPage.banner = (res && res.error) ? res.error : "Error"
            }
        })
    }

    Component.onCompleted: refreshPower()
    onStatusChanged: {
        if (status === PageStatus.Active) refreshPower()
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: col.height + Theme.paddingLarge * 2

        PullDownMenu {
            MenuItem {
                text: appWindow.tr("power_refresh")
                onClicked: powerPage.refreshPower()
            }
        }

        Column {
            id: col
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: appWindow.tr("power_title")
                description: powerPage.banner
            }

            SectionHeader {
                text: appWindow.tr("power_techweb_section")
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                text: appWindow.tr("power_techweb_desc")
                font.pixelSize: Theme.fontSizeExtraSmall
                color: "#1de9b6"
                wrapMode: Text.Wrap
            }

            SectionHeader {
                text: "Waydroid / Android"
            }

            Rectangle {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                height: wdCol.height + Theme.paddingMedium * 2
                radius: Theme.paddingMedium
                color: Theme.rgba(Theme.highlightBackgroundColor, 0.14)
                border.width: 1
                border.color: powerPage.wdState === "FROZEN"
                              ? "#1de9b6"
                              : (powerPage.wdState === "RUNNING" ? "#ff9f43" : Theme.rgba(Theme.highlightColor, 0.4))

                Column {
                    id: wdCol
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
                        text: !powerPage.wdInstalled
                              ? appWindow.tr("power_wd_missing")
                              : (powerPage.wdState === "FROZEN"
                                 ? appWindow.tr("power_wd_frozen")
                                 : (powerPage.wdState === "RUNNING"
                                    ? appWindow.tr("power_wd_running")
                                    : appWindow.tr("power_wd_stopped")))
                        font.pixelSize: Theme.fontSizeSmall
                        font.bold: true
                        color: powerPage.wdState === "FROZEN"
                               ? "#1de9b6"
                               : (powerPage.wdState === "RUNNING" ? "#ffbe76" : Theme.primaryColor)
                        wrapMode: Text.Wrap
                    }

                    Label {
                        visible: powerPage.wdInstalled && powerPage.wdProcs > 0
                        width: parent.width
                        text: powerPage.wdProcs + " proc • " + powerPage.wdPssMb.toFixed(1) + " MB PSS"
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                    }
                }
            }

            Button {
                visible: powerPage.wdInstalled && powerPage.wdState === "RUNNING"
                enabled: !powerPage.busy
                anchors.horizontalCenter: parent.horizontalCenter
                text: appWindow.tr("power_wd_btn_freeze")
                onClicked: powerPage.runAction("freeze")
            }

            Button {
                visible: powerPage.wdInstalled && powerPage.wdState === "FROZEN"
                enabled: !powerPage.busy
                anchors.horizontalCenter: parent.horizontalCenter
                text: appWindow.tr("power_wd_btn_unfreeze")
                onClicked: powerPage.runAction("unfreeze")
            }

            Button {
                visible: powerPage.wdInstalled && (powerPage.wdState === "RUNNING" || powerPage.wdState === "FROZEN")
                enabled: !powerPage.busy
                anchors.horizontalCenter: parent.horizontalCenter
                text: appWindow.tr("power_wd_btn_stop")
                onClicked: powerPage.runAction("stop")
            }

            Button {
                visible: powerPage.wdInstalled && powerPage.wdState === "STOPPED"
                enabled: !powerPage.busy
                anchors.horizontalCenter: parent.horizontalCenter
                text: appWindow.tr("power_wd_btn_start")
                onClicked: powerPage.runAction("start")
            }

            BusyIndicator {
                visible: powerPage.busy
                running: powerPage.busy
                anchors.horizontalCenter: parent.horizontalCenter
                size: BusyIndicatorSize.Small
            }

            Label {
                visible: powerPage.wdInstalled
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                text: appWindow.tr("power_wd_hint")
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
                wrapMode: Text.Wrap
            }
        }

        VerticalScrollDecorator {}
    }
}
