pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// What the lighting needs to work, and how far along it is.
Kirigami.Dialog {
    id: root
    required property var editor
    readonly property var status: editor.status
    readonly property bool running: !status.error && status.connected !== undefined
    readonly property bool serviceOn: running && editor.login.enabled
    readonly property string keyAccess: editor.setup.keyAccess

    title: qsTr("Set up your keyboard")
    preferredWidth: Kirigami.Units.gridUnit * 30
    maximumWidth: preferredWidth
    padding: Kirigami.Units.gridUnit
    standardButtons: QQC2.Dialog.NoButton
    customFooterActions: Kirigami.Action {
        text: qsTr("Done")
        icon.name: "dialog-ok"
        onTriggered: root.close()
    }
    onClosed: editor.setup.finish()

    // Plugging the keyboard in changes the access without telling anyone.
    Timer {
        interval: 1000
        repeat: true
        triggeredOnStart: true
        running: root.visible
        onTriggered: root.editor.setup.refresh()
    }

    component Step: RowLayout {
        id: step
        property bool ok
        property bool optional
        property string title
        property string text
        default property alias actions: actionRow.data

        spacing: Kirigami.Units.largeSpacing
        Layout.fillWidth: true
        Kirigami.Icon {
            Layout.alignment: Qt.AlignTop
            Layout.preferredWidth: Kirigami.Units.iconSizes.medium
            Layout.preferredHeight: Kirigami.Units.iconSizes.medium
            source: step.ok ? "emblem-success" : step.optional ? "emblem-information" : "emblem-warning"
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            Kirigami.Heading { Layout.fillWidth: true; level: 4; text: step.title; wrapMode: Text.Wrap }
            QQC2.Label { Layout.fillWidth: true; text: step.text; textFormat: Text.PlainText; wrapMode: Text.Wrap }
            RowLayout { id: actionRow }
        }
    }

    ColumnLayout {
        spacing: Kirigami.Units.gridUnit

        Step {
            ok: root.serviceOn
            title: qsTr("Lighting service")
            text: root.serviceOn ? qsTr("Running, and starts when you log in.")
                : root.running ? qsTr("Running, but it does not start when you log in.")
                : qsTr("Not running. It lights the keyboard, also while this window is closed.")
            QQC2.Button {
                objectName: "turnOn"
                visible: !root.serviceOn
                text: qsTr("Turn on")
                icon.name: "system-run"
                onClicked: root.editor.login.turnOn()
            }
        }
        Step {
            ok: root.status.connected === true
            title: qsTr("Keyboard")
            text: ok ? qsTr("Connected.")
                : root.status.access_denied ? qsTr("Found, but not accessible yet. Unplug the keyboard and plug it in again.")
                : root.running ? qsTr("Not found. Plug in a wired G915 X. The wireless model is not supported.")
                : qsTr("Waiting for the lighting service.")
        }
        Kirigami.Separator { Layout.fillWidth: true }
        Step {
            ok: root.keyAccess === "allowed"
            optional: true
            title: qsTr("Typing effects and G keys (optional)")
            text: {
                switch (root.keyAccess) {
                case "allowed": return qsTr("Key presses can be read.");
                case "reconnect": return qsTr("Almost done. Unplug the keyboard and plug it in again.");
                case "no_evdev": return qsTr("These need the python-evdev package. Install it, then restart this app and the lighting service.");
                default: return qsTr("These need to read what you press on this keyboard. Allowing it lets every program you run read those key presses too, including passwords. You will be asked for your password.");
                }
            }
            QQC2.Button {
                objectName: "allowKeys"
                visible: root.keyAccess === "denied"
                text: qsTr("Allow")
                icon.name: "lock"
                onClicked: root.editor.setup.allowKeys()
            }
            QQC2.Button {
                visible: root.editor.setup.ruleInstalled
                text: qsTr("Stop allowing")
                icon.name: "edit-undo"
                onClicked: root.editor.setup.disallowKeys()
            }
        }
    }
}
