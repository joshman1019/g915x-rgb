pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.kquickcontrols as KQuickControls

ColumnLayout {
    id: root
    required property var editor

    spacing: Kirigami.Units.largeSpacing

    QQC2.Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        text: qsTr("Choose what each G key does: switch the lighting profile, press keys such as a shortcut, or type text.")
    }

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        visible: root.editor.status.typing_available === false
        type: Kirigami.MessageType.Warning
        text: qsTr("The service cannot read this keyboard's key presses, so the G keys will not work. See /usr/share/doc/g915x-rgb for how to allow it.")
    }

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        visible: text !== ""
        type: root.editor.status.macro_access === "asking" ? Kirigami.MessageType.Information
                                                           : Kirigami.MessageType.Warning
        text: {
            switch (root.editor.status.macro_access) {
            case "asking": return qsTr("To press keys or type text, allow keyboard control when Plasma asks.");
            case "denied": return qsTr("Keyboard control was not allowed, so G keys that press keys or type text do nothing.");
            case "unavailable": return qsTr("G keys cannot press keys or type text: this needs KDE Plasma's remote desktop portal.");
            default: return "";
            }
        }
        actions: Kirigami.Action {
            visible: root.editor.status.macro_access === "denied"
            text: qsTr("Ask again")
            icon.name: "view-refresh"
            onTriggered: root.editor.gkeys.retryAccess()
        }
    }

    Repeater {
        model: root.editor.gkeys.items

        delegate: RowLayout {
            required property var modelData
            required property int index

            Layout.fillWidth: true
            spacing: Kirigami.Units.largeSpacing

            QQC2.Label {
                Layout.preferredWidth: 50
                text: modelData.name
            }

            QQC2.ComboBox {
                id: actionBox
                Layout.preferredWidth: 180
                model: [
                    { text: qsTr("No action"), value: "" },
                    { text: qsTr("Switch profile"), value: "switch_profile" },
                    { text: qsTr("Press keys"), value: "keys" },
                    { text: qsTr("Type text"), value: "text" }
                ]
                textRole: "text"
                valueRole: "value"

                Component.onCompleted: {
                    currentIndex = Math.max(0, indexOfValue(modelData.type));
                }

                // Clearing saves at once; the others save once their value is chosen.
                onActivated: {
                    if (currentValue === "") {
                        root.editor.gkeys.setAction(modelData.address, "", "");
                    } else if (currentValue === "keys") {
                        keysItem.startCapturing();
                    } else if (currentValue === "text") {
                        textField.forceActiveFocus();
                    }
                }
            }

            Item {
                Layout.fillWidth: true
                visible: actionBox.currentValue === ""
            }

            QQC2.ComboBox {
                id: targetBox
                Layout.fillWidth: true
                visible: actionBox.currentValue === "switch_profile"
                model: root.editor.profiles.map(profile => profile.name)
                currentIndex: modelData.type === "switch_profile" ? model.indexOf(modelData.value) : -1
                displayText: currentIndex < 0 ? qsTr("Choose a profile") : currentText
                onActivated: root.editor.gkeys.setAction(modelData.address, "switch_profile", currentText)
            }

            KQuickControls.KeySequenceItem {
                id: keysItem
                Layout.fillWidth: true
                visible: actionBox.currentValue === "keys"
                keySequence: modelData.type === "keys" ? modelData.value : ""
                multiKeyShortcutsAllowed: true
                patterns: KQuickControls.ShortcutPattern.Key | KQuickControls.ShortcutPattern.ModifierAndKey
                checkForConflictsAgainst: KQuickControls.ShortcutType.None
                onKeySequenceModified: root.editor.gkeys.setKeys(modelData.address, keySequence)
            }

            QQC2.TextField {
                id: textField
                Layout.fillWidth: true
                visible: actionBox.currentValue === "text"
                text: modelData.type === "text" ? modelData.value : ""
                placeholderText: qsTr("Text to type")
                onEditingFinished: {
                    if (text !== "") {
                        root.editor.gkeys.setAction(modelData.address, "text", text);
                    } else if (modelData.type === "text") {
                        root.editor.gkeys.setAction(modelData.address, "", "");
                    }
                }
            }
        }
    }

    Kirigami.Separator { Layout.fillWidth: true }

    QQC2.Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        textFormat: Text.StyledText
        text: qsTr("To have a G key open an application or run a command, use KDE's shortcut settings:"
                   + "<ol>"
                   + "<li>Click <b>Open KDE shortcuts</b> below.</li>"
                   + "<li>Click <b>Add New</b> at the top right and choose <b>Command or Script</b>.</li>"
                   + "<li>Enter the command, such as <i>konsole</i>, and a name, such as <i>Open Konsole</i>. Click <b>Add</b>.</li>"
                   + "<li>With the new entry selected under <b>Commands</b>, click <b>Add…</b> under <b>Custom shortcuts</b>, then press the G key.</li>"
                   + "<li>Click <b>Apply</b>.</li>"
                   + "</ol>"
                   + "KDE may show the G key under its own name, such as \"Tools\" for G1. That is expected, and the shortcut still works.")
    }

    QQC2.Button {
        text: qsTr("Open KDE shortcuts")
        icon.name: "configure-shortcuts"
        onClicked: root.editor.gkeys.openShortcutSettings()
    }
}
