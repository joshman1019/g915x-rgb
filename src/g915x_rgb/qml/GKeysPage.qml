pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.kquickcontrols as KQuickControls

GridLayout {
    id: root
    required property var editor
    // The G key chosen here or on the keyboard above.
    readonly property var current: editor.gkeys.current
    readonly property var usedBy: editor.rules.patternsUsing(editor.gkeys.currentSet)
    readonly property var types: [
        { text: qsTr("No action"), value: "" },
        { text: qsTr("Switch profile"), value: "switch_profile" },
        { text: qsTr("Press keys"), value: "keys" },
        { text: qsTr("Type text"), value: "text" }
    ]

    columns: width > Kirigami.Units.gridUnit * 36 ? 2 : 1
    columnSpacing: Kirigami.Units.largeSpacing
    rowSpacing: Kirigami.Units.largeSpacing

    function describe(item): string {
        switch (item.type) {
        case "switch_profile": return item.value ? qsTr("Switch to %1").arg(item.value) : qsTr("Choose a profile");
        case "keys": return qsTr("Press %1").arg(item.value);
        case "text": return qsTr("Type “%1”").arg(item.value);
        default: return qsTr("No action");
        }
    }

    // Show what is saved for the chosen key.
    function load(): void {
        typeBox.currentIndex = types.findIndex(type => type.value === current.type);
        keysItem.keySequence = current.type === "keys" ? current.value : "";
        textField.text = current.type === "text" ? current.value : "";
    }

    onCurrentChanged: load()
    Component.onCompleted: load()

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        Layout.row: 0
        Layout.columnSpan: root.columns
        visible: root.editor.status.typing_available === false
        type: Kirigami.MessageType.Warning
        text: qsTr("The service cannot read this keyboard's key presses, so the G keys will not work.")
        actions: Kirigami.Action {
            text: qsTr("Set up…")
            icon.name: "configure"
            onTriggered: root.editor.setup.open()
        }
    }
    Kirigami.InlineMessage {
        Layout.fillWidth: true
        Layout.row: 1
        Layout.columnSpan: root.columns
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

    Panel {
        title: qsTr("G keys")
        // Below the editor when there is one column, so the editor stays in view.
        Layout.row: root.columns === 1 ? 3 : 2
        Layout.column: 0
        Layout.preferredWidth: 1
        actions: RowLayout {
            QQC2.Label { text: qsTr("Set:") }
            QQC2.ComboBox {
                objectName: "gkeySets"
                model: root.editor.gkeys.sets
                currentIndex: model.indexOf(root.editor.gkeys.currentSet)
                Accessible.name: qsTr("G-key set")
                // Taking the focus saves text still being typed, in the set it is for.
                onPressedChanged: if (pressed) forceActiveFocus()
                onActivated: root.editor.gkeys.selectSet(currentText)
            }
            IconButton { icon.name: "list-add"; text: qsTr("New set"); onClicked: addDialog.open() }
            IconButton {
                icon.name: "overflow-menu"
                text: qsTr("More for this set")
                enabled: !root.editor.gkeys.isDefaultSet
                down: pressed || setMenu.visible
                onClicked: setMenu.popup(this, 0, height)
                QQC2.Menu {
                    id: setMenu
                    QQC2.MenuItem { icon.name: "edit-rename"; text: qsTr("Rename…"); onTriggered: renameDialog.open() }
                    QQC2.MenuItem { icon.name: "edit-delete"; text: qsTr("Delete…"); onTriggered: deleteDialog.open() }
                }
            }
        }
        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            color: Kirigami.Theme.disabledTextColor
            text: root.editor.gkeys.isDefaultSet ? qsTr("Used unless an app rule chooses another set.")
                : root.usedBy.length > 0 ? qsTr("Used by app rules: %1").arg(root.usedBy.join(", "))
                : qsTr("Not used yet. Choose this set in an app rule.")
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Repeater {
                model: root.editor.gkeys.items
                delegate: QQC2.ItemDelegate {
                    id: row
                    required property var modelData
                    Layout.fillWidth: true
                    highlighted: modelData.address === root.current.address
                    Accessible.name: qsTr("%1: %2").arg(modelData.name).arg(root.describe(modelData))
                    // Taking the focus saves text still being typed for the previous key.
                    onPressed: forceActiveFocus()
                    onClicked: root.editor.gkeys.select(modelData.address)
                    contentItem: RowLayout {
                        QQC2.Label {
                            Layout.preferredWidth: Kirigami.Units.gridUnit * 2
                            text: row.modelData.name
                            font.bold: true
                        }
                        QQC2.Label {
                            Layout.fillWidth: true
                            text: root.describe(row.modelData)
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            opacity: row.modelData.type === "" ? 0.6 : 1
                        }
                    }
                }
            }
        }
    }

    ColumnLayout {
        Layout.row: 2
        Layout.column: root.columns - 1
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        Layout.alignment: Qt.AlignTop
        spacing: Kirigami.Units.largeSpacing

        Panel {
            title: qsTr("When %1 is pressed").arg(root.current.name)
            QQC2.ComboBox {
                id: typeBox
                Layout.fillWidth: true
                model: root.types
                textRole: "text"
                valueRole: "value"
                Accessible.name: qsTr("Action")
                // Clearing saves at once; the others save once their value is chosen.
                onActivated: {
                    if (currentValue === "")
                        root.editor.gkeys.setAction(root.current.address, "", "");
                    else if (currentValue === "keys")
                        keysItem.startCapturing();
                    else if (currentValue === "text")
                        textField.forceActiveFocus();
                }
            }
            QQC2.ComboBox {
                Layout.fillWidth: true
                visible: typeBox.currentValue === "switch_profile"
                model: root.editor.profiles.map(profile => profile.name)
                currentIndex: root.current.type === "switch_profile" ? model.indexOf(root.current.value) : -1
                displayText: currentIndex < 0 ? qsTr("Choose a profile") : currentText
                Accessible.name: qsTr("Profile")
                onActivated: root.editor.gkeys.setAction(root.current.address, "switch_profile", currentText)
            }
            KQuickControls.KeySequenceItem {
                id: keysItem
                visible: typeBox.currentValue === "keys"
                multiKeyShortcutsAllowed: true
                patterns: KQuickControls.ShortcutPattern.Key | KQuickControls.ShortcutPattern.ModifierAndKey
                checkForConflictsAgainst: KQuickControls.ShortcutType.None
                onKeySequenceModified: root.editor.gkeys.setKeys(root.current.address, keySequence)
            }
            QQC2.TextField {
                id: textField
                Layout.fillWidth: true
                visible: typeBox.currentValue === "text"
                placeholderText: qsTr("Text to type")
                Accessible.name: placeholderText
                onEditingFinished: {
                    if (text !== "")
                        root.editor.gkeys.setAction(root.current.address, "text", text);
                    else if (root.current.type === "text")
                        root.editor.gkeys.setAction(root.current.address, "", "");
                }
            }
        }

        Panel {
            title: qsTr("Open an application or run a command")
            QQC2.Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("KDE's shortcut settings can do this with any G key.")
            }
            QQC2.Label {
                Layout.fillWidth: true
                visible: steps.checked
                wrapMode: Text.Wrap
                textFormat: Text.StyledText
                text: qsTr("<ol>"
                           + "<li>Click <b>Open KDE shortcuts</b> below.</li>"
                           + "<li>Click <b>Add New</b> at the top right and choose <b>Command or Script</b>.</li>"
                           + "<li>Enter the command, such as <i>konsole</i>, and a name, such as <i>Open Konsole</i>. Click <b>Add</b>.</li>"
                           + "<li>With the new entry selected under <b>Commands</b>, click <b>Add…</b> under <b>Custom shortcuts</b>, then press the G key.</li>"
                           + "<li>Click <b>Apply</b>.</li>"
                           + "</ol>"
                           + "KDE may show the G key under its own name, such as \"Tools\" for G1. That is expected, and the shortcut still works.")
            }
            Flow {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                QQC2.Button { text: qsTr("Open KDE shortcuts"); icon.name: "configure-shortcuts"; onClicked: root.editor.gkeys.openShortcutSettings() }
                QQC2.Button { id: steps; checkable: true; text: qsTr("Show steps"); icon.name: "help-hint" }
            }
        }
    }

    NameDialog {
        id: addDialog
        title: qsTr("New G-key set")
        description: qsTr("Set name")
        onNamed: name => root.editor.gkeys.addSet(name)
    }
    NameDialog {
        id: renameDialog
        title: qsTr("Rename G-key set")
        description: qsTr("Set name")
        initial: root.editor.gkeys.currentSet
        onNamed: name => root.editor.gkeys.renameSet(name)
    }
    Kirigami.PromptDialog {
        id: deleteDialog
        title: qsTr("Delete G-key set")
        subtitle: qsTr("Delete “%1”?").arg(root.editor.gkeys.currentSet)
            + (root.usedBy.length > 0 ? " " + qsTr("App rules that use it will use the Default set.") : "")
        standardButtons: Kirigami.Dialog.Ok | Kirigami.Dialog.Cancel
        onAccepted: root.editor.gkeys.deleteSet()
    }
}
