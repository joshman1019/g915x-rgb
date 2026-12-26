pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: root
    required property var editor
    readonly property var status: editor.status
    readonly property bool hasBattery: (status.battery_percent ?? -1) >= 0
    readonly property var minutes: [0, 1, 5, 15, 30]
    readonly property var lockActions: ["off", "keep", "profile"]

    spacing: Kirigami.Units.largeSpacing

    // A setting's name on the left and its control on the right.
    component Setting: RowLayout {
        id: setting
        property string label
        Layout.fillWidth: true
        QQC2.Label { Layout.fillWidth: true; text: setting.label; wrapMode: Text.Wrap }
    }

    // A switch for a color that is empty when off.
    component LockColor: Setting {
        id: lock
        property string option
        property string initial
        readonly property string value: root.editor.options[option]
        ColorButton {
            visible: lock.value !== ""
            description: lock.label
            value: "#" + (lock.value || lock.initial)
            onPicked: color => root.editor.setOption(lock.option, color.slice(1))
        }
        QQC2.Switch {
            Accessible.name: lock.label
            checked: lock.value !== ""
            onToggled: root.editor.setOption(lock.option, checked ? lock.initial : "")
        }
    }

    Panel {
        title: qsTr("Keyboard")
        actions: QQC2.Button { text: qsTr("Set up…"); icon.name: "configure"; onClicked: root.editor.setup.open() }
        Setting {
            label: qsTr("Connection")
            QQC2.Label {
                text: root.status.error ? qsTr("The lighting service is not running")
                    : root.status.access_denied ? qsTr("Access denied. Reconnect the keyboard.")
                    : root.status.connected ? qsTr("Connected") : qsTr("Not connected")
            }
        }
        Setting {
            label: qsTr("Layout")
            QQC2.ComboBox {
                Layout.preferredWidth: Kirigami.Units.gridUnit * 14
                Accessible.name: parent.label
                model: [qsTr("US (ANSI)"), qsTr("European (ISO)")]
                currentIndex: root.editor.options.layout === "iso" ? 1 : 0
                onActivated: index => root.editor.setLayout(index === 1 ? "iso" : "ansi")
            }
        }
        Kirigami.InlineMessage {
            Layout.fillWidth: true
            visible: root.editor.options.layout !== root.editor.shownLayout
            type: Kirigami.MessageType.Information
            text: qsTr("Quit this app and open it again to show and color the keys of the new layout.")
        }
        Setting {
            label: qsTr("Battery")
            visible: root.hasBattery
            QQC2.Label {
                text: root.status.battery_charging ? qsTr("%1%, charging").arg(root.status.battery_percent)
                                                   : qsTr("%1%").arg(root.status.battery_percent)
            }
        }
        Setting {
            label: qsTr("Show low battery on the G keys")
            visible: root.hasBattery
            QQC2.Switch {
                Accessible.name: parent.label
                checked: root.editor.options.battery_gkeys
                onToggled: root.editor.setOption("battery_gkeys", checked)
            }
        }
    }
    Panel {
        title: qsTr("Lighting")
        actions: QQC2.Switch {
            text: qsTr("On")
            checked: root.editor.options.lights_on
            onToggled: root.editor.setOption("lights_on", checked)
        }
        Setting {
            label: qsTr("Brightness of every profile")
            enabled: root.editor.options.lights_on
            QQC2.Slider {
                id: brightness
                Layout.preferredWidth: Kirigami.Units.gridUnit * 11
                Accessible.name: parent.label
                from: 5
                to: 100
                stepSize: 5
                // The service reports each change back; ignore that while dragging.
                Binding on value { when: !brightness.pressed; value: root.editor.options.brightness; restoreMode: Binding.RestoreNone }
                onMoved: root.editor.setOption("brightness", value)
            }
            QQC2.Label {
                Layout.preferredWidth: Kirigami.Units.gridUnit * 2.5
                horizontalAlignment: Text.AlignRight
                text: qsTr("%1%").arg(root.editor.options.brightness)
            }
        }
        LockColor { label: qsTr("Light up Caps Lock while it is on"); option: "caps_lock_color"; initial: "ff3030" }
        LockColor { label: qsTr("Light up Num Lock while it is on"); option: "num_lock_color"; initial: "30ff60" }
        Setting {
            label: qsTr("When the screen locks")
            QQC2.ComboBox {
                Layout.preferredWidth: Kirigami.Units.gridUnit * 14
                Accessible.name: parent.label
                model: [qsTr("Turn off the lighting"), qsTr("Keep the lighting"), qsTr("Show a profile")]
                currentIndex: root.lockActions.indexOf(root.editor.options.lock_action)
                onActivated: index => root.editor.setOption("lock_action", root.lockActions[index])
            }
        }
        Setting {
            label: qsTr("Lock screen profile")
            visible: root.editor.options.lock_action === "profile"
            QQC2.ComboBox {
                Layout.preferredWidth: Kirigami.Units.gridUnit * 14
                Accessible.name: parent.label
                model: root.editor.profiles.map(p => p.name)
                currentIndex: model.indexOf(root.editor.options.lock_profile)
                displayText: currentIndex < 0 ? qsTr("Choose a profile") : currentText
                onActivated: root.editor.setOption("lock_profile", currentText)
            }
        }
        Setting {
            label: qsTr("Dim when idle")
            enabled: root.status.idle_available !== false
            QQC2.ComboBox {
                Layout.preferredWidth: Kirigami.Units.gridUnit * 14
                Accessible.name: parent.label
                model: root.minutes.map(m => m === 0 ? qsTr("Never") : m === 1 ? qsTr("After 1 minute") : qsTr("After %1 minutes").arg(m))
                currentIndex: root.minutes.indexOf(root.editor.options.idle_minutes)
                onActivated: index => root.editor.setOption("idle_minutes", root.minutes[index])
            }
        }
    }
    Panel {
        title: qsTr("Starting and closing")
        Setting {
            label: qsTr("Start lighting at login")
            QQC2.Switch {
                Accessible.name: parent.label
                checked: root.editor.login.enabled
                onToggled: root.editor.login.setEnabled(checked)
            }
        }
        Setting {
            label: qsTr("Show an icon in the system tray, and keep running when the window closes")
            QQC2.Switch {
                Accessible.name: parent.label
                checked: root.editor.tray.enabled
                onToggled: root.editor.tray.setEnabled(checked)
            }
        }
    }
}
