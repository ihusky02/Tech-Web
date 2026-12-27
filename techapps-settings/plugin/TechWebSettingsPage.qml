// SPDX-License-Identifier: GPL-3.0-or-later
// TechWebSettingsPage.qml - Drop-in Tech-Web settings page for Sailfish OS Settings > TechApps
import QtQuick 2.0
import Sailfish.Silica 1.0
import io.thp.pyotherside 1.5

Page {
    id: page

    allowedOrientations: Orientation.All
    property string uiLang: Qt.locale().name.slice(0, 2).toLowerCase()
    property var cfg: ({
        "version": "0.2.7",
        "engineInstalled": false,
        "gpuModel": "",
        "gpuMode": "auto",
        "effectiveMode": "software",
        "recommendedMode": "software",
        "scaleOverride": 0.0,
        "scaleFactor": 3.0,
        "defaultUa": "mobile",
        "drmInstalled": false,
        "drmEnabled": false,
        "sitePermissions": {
            "geolocation": 3,
            "media_stream_camera": 3,
            "media_stream_mic": 3,
            "sensors": 2,
            "notifications": 2,
            "clipboard": 3
        },
        "updateChannel": "stable",
        "crashFallbackCount": 0
    })

    readonly property var gpuModes: [
        { "id": "auto",        "pl": "Automatyczny",          "en": "Automatic" },
        { "id": "accelerated", "pl": "Akcelerowany EGL",      "en": "Accelerated EGL" },
        { "id": "safe_gles",   "pl": "Bezpieczny ANGLE GLES", "en": "Safe ANGLE GLES" },
        { "id": "software",    "pl": "Programowy (CPU)",      "en": "Software (CPU)" }
    ]

    readonly property var scaleOptions: [
        { "val": 0.0, "pl": "Automatyczna",         "en": "Automatic" },
        { "val": 2.0, "pl": "2.0x (Więcej treści)", "en": "2.0x (Compact)" },
        { "val": 2.5, "pl": "2.5x (Zbalansowana)",  "en": "2.5x (Balanced)" },
        { "val": 3.0, "pl": "3.0x (Komfortowa)",    "en": "3.0x (Comfortable)" },
        { "val": 3.5, "pl": "3.5x (Duża)",          "en": "3.5x (Large)" }
    ]

    function t(plStr, enStr) {
        return uiLang === "pl" ? plStr : enStr
    }

    function permToIndex(val) {
        if (val === 1) return 1
        if (val === 2) return 2
        return 0
    }

    function syncControls() {
        var gi = 0
        for (var i = 0; i < gpuModes.length; i++) {
            if (gpuModes[i].id === cfg.gpuMode) { gi = i; break }
        }
        gpuCombo.currentIndex = gi

        var si = 0
        var so = Number(cfg.scaleOverride) || 0.0
        for (var j = 0; j < scaleOptions.length; j++) {
            if (Math.abs(scaleOptions[j].val - so) < 0.05) { si = j; break }
        }
        scaleCombo.currentIndex = si
        uaCombo.currentIndex = cfg.defaultUa === "desktop" ? 1 : 0
        chCombo.currentIndex = cfg.updateChannel === "alpha" ? 1 : 0

        var p = cfg.sitePermissions || {}
        geoCombo.currentIndex = permToIndex(p.geolocation)
        camCombo.currentIndex = permToIndex(p.media_stream_camera)
        micCombo.currentIndex = permToIndex(p.media_stream_mic)
        notiCombo.currentIndex = permToIndex(p.notifications)
        clipCombo.currentIndex = permToIndex(p.clipboard)
    }

    function savePatch(patch) {
        py.call("techweb_settings_helper.save_settings", [patch], function(res) {
            if (res) {
                page.cfg = res
                page.syncControls()
            }
        })
    }

    function savePerm(key, val) {
        var p = {}
        p[key] = val
        savePatch({ "sitePermissions": p })
    }

    Python {
        id: py
        Component.onCompleted: {
            addImportPath("/usr/share/techapps-settings/apps.d")
            importModule("techweb_settings_helper", function() {
                py.call("techweb_settings_helper.get_settings", [], function(res) {
                    if (res) {
                        page.cfg = res
                        page.syncControls()
                    }
                })
            })
        }
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: col.height + Theme.paddingLarge * 2

        Column {
            id: col
            width: parent.width
            spacing: Theme.paddingSmall

            PageHeader {
                title: "Tech-Web"
                description: "v" + cfg.version + " • " + (cfg.gpuModel || "Chromium Ozone-Wayland")
            }

            SectionHeader {
                text: page.t("Grafika i wyświetlanie", "Graphics & Display")
            }

            DetailItem {
                label: page.t("Silnik Chromium", "Chromium Engine")
                value: cfg.engineInstalled ? page.t("Zainstalowany", "Installed") : page.t("Brak", "Not installed")
            }

            DetailItem {
                label: page.t("Aktywny tryb GPU", "Effective GPU Mode")
                value: cfg.effectiveMode + " (" + page.t("skala ", "scale ") + cfg.scaleFactor + "x)"
            }

            ComboBox {
                id: gpuCombo
                label: page.t("Preferowany tryb GPU", "Preferred GPU Mode")
                menu: ContextMenu {
                    Repeater {
                        model: page.gpuModes
                        delegate: MenuItem {
                            text: page.t(modelData.pl, modelData.en)
                            onClicked: page.savePatch({ "gpuMode": modelData.id })
                        }
                    }
                }
            }

            ComboBox {
                id: scaleCombo
                label: page.t("Skala interfejsu", "UI Scale Factor")
                menu: ContextMenu {
                    Repeater {
                        model: page.scaleOptions
                        delegate: MenuItem {
                            text: page.t(modelData.pl, modelData.en)
                            onClicked: page.savePatch({ "scaleOverride": modelData.val })
                        }
                    }
                }
            }

            ComboBox {
                id: uaCombo
                label: page.t("Domyślny User-Agent", "Default User-Agent")
                menu: ContextMenu {
                    MenuItem {
                        text: page.t("Mobilny (Android / Sailfish)", "Mobile (Android / Sailfish)")
                        onClicked: page.savePatch({ "defaultUa": "mobile" })
                    }
                    MenuItem {
                        text: page.t("Komputerowy (Desktop)", "Desktop")
                        onClicked: page.savePatch({ "defaultUa": "desktop" })
                    }
                }
            }

            SectionHeader {
                text: "Widevine DRM (L3)"
            }

            TextSwitch {
                text: page.t("Włącz Widevine DRM", "Enable Widevine DRM")
                description: cfg.drmInstalled
                             ? page.t("Moduł Widevine L3 zainstalowany (współdzielony również z Tech-Music).", "Widevine L3 CDM installed (also shared with Tech-Music).")
                             : page.t("Moduł Widevine nie jest jeszcze zainstalowany — zainstaluj go z poziomu aplikacji Tech-Web.", "Widevine CDM is not installed yet — install it inside Tech-Web.")
                enabled: !!cfg.drmInstalled
                checked: !!cfg.drmEnabled
                onClicked: page.savePatch({ "drmEnabled": checked })
            }

            SectionHeader {
                text: page.t("Domyślne uprawnienia stron", "Default Site Permissions")
            }

            ComboBox {
                id: geoCombo
                label: page.t("Lokalizacja (GPS)", "Location (GPS)")
                menu: ContextMenu {
                    MenuItem { text: page.t("Pytaj", "Ask"); onClicked: page.savePerm("geolocation", 3) }
                    MenuItem { text: page.t("Zezwalaj", "Allow"); onClicked: page.savePerm("geolocation", 1) }
                    MenuItem { text: page.t("Blokuj", "Block"); onClicked: page.savePerm("geolocation", 2) }
                }
            }

            ComboBox {
                id: camCombo
                label: page.t("Kamera", "Camera")
                menu: ContextMenu {
                    MenuItem { text: page.t("Pytaj", "Ask"); onClicked: page.savePerm("media_stream_camera", 3) }
                    MenuItem { text: page.t("Zezwalaj", "Allow"); onClicked: page.savePerm("media_stream_camera", 1) }
                    MenuItem { text: page.t("Blokuj", "Block"); onClicked: page.savePerm("media_stream_camera", 2) }
                }
            }

            ComboBox {
                id: micCombo
                label: page.t("Mikrofon", "Microphone")
                menu: ContextMenu {
                    MenuItem { text: page.t("Pytaj", "Ask"); onClicked: page.savePerm("media_stream_mic", 3) }
                    MenuItem { text: page.t("Zezwalaj", "Allow"); onClicked: page.savePerm("media_stream_mic", 1) }
                    MenuItem { text: page.t("Blokuj", "Block"); onClicked: page.savePerm("media_stream_mic", 2) }
                }
            }

            ComboBox {
                id: notiCombo
                label: page.t("Powiadomienia", "Notifications")
                menu: ContextMenu {
                    MenuItem { text: page.t("Pytaj", "Ask"); onClicked: page.savePerm("notifications", 3) }
                    MenuItem { text: page.t("Zezwalaj", "Allow"); onClicked: page.savePerm("notifications", 1) }
                    MenuItem { text: page.t("Blokuj", "Block"); onClicked: page.savePerm("notifications", 2) }
                }
            }

            ComboBox {
                id: clipCombo
                label: page.t("Schowek", "Clipboard")
                menu: ContextMenu {
                    MenuItem { text: page.t("Pytaj", "Ask"); onClicked: page.savePerm("clipboard", 3) }
                    MenuItem { text: page.t("Zezwalaj", "Allow"); onClicked: page.savePerm("clipboard", 1) }
                    MenuItem { text: page.t("Blokuj", "Block"); onClicked: page.savePerm("clipboard", 2) }
                }
            }

            SectionHeader {
                text: page.t("Aktualizacje", "Updates")
            }

            ComboBox {
                id: chCombo
                label: page.t("Kanał aktualizacji", "Update Channel")
                menu: ContextMenu {
                    MenuItem { text: "Stable"; onClicked: page.savePatch({ "updateChannel": "stable" }) }
                    MenuItem { text: "Alpha";  onClicked: page.savePatch({ "updateChannel": "alpha" }) }
                }
            }
        }

        VerticalScrollDecorator {}
    }
}
