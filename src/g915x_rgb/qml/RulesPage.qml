pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: root
    required property var editor
    readonly property var names: editor.profiles.map(p => p.name)
    // A rule takes one line where there is room, and two where there is not.
    readonly property int columns: width > Kirigami.Units.gridUnit * 36 ? 2 : 1

    spacing: Kirigami.Units.largeSpacing

    component FieldLabel: QQC2.Label {
        Layout.fillWidth: true
        color: Kirigami.Theme.disabledTextColor
        elide: Text.ElideRight
    }

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        visible: root.editor.rules.enabled && root.editor.status.auto_switch === false
        type: Kirigami.MessageType.Information
        text: qsTr("Switching by application needs KDE Plasma.")
    }
    Panel {
        title: qsTr("Switch profile by application")
        actions: QQC2.Switch {
            text: qsTr("Enabled")
            checked: root.editor.rules.enabled
            onToggled: root.editor.rules.setEnabled(checked)
        }
        Repeater {
            id: rules
            model: root.editor.rules.items
            delegate: GridLayout {
                id: rule
                required property string pattern
                required property string title
                required property string profile
                required property string transition
                required property int index

                // Save a field, or show the old value again if it cannot be empty.
                function save(field, name, value) {
                    if (field.text !== value() && !root.editor.rules.update(index, name, field.text))
                        field.text = Qt.binding(value);
                }

                // Above the first rule, or every rule when each takes two lines.
                readonly property bool labelled: index === 0 || root.columns === 1

                columns: root.columns
                uniformCellWidths: true
                GridLayout {
                    columns: 2
                    Layout.alignment: Qt.AlignTop
                    uniformCellWidths: true
                    FieldLabel { visible: rule.labelled; text: qsTr("Application") }
                    FieldLabel { visible: rule.labelled; text: qsTr("Title contains") }
                    QQC2.TextField {
                        id: application
                        Layout.fillWidth: true
                        text: rule.pattern
                        placeholderText: qsTr("Any application")
                        Accessible.name: qsTr("Application")
                        onEditingFinished: rule.save(application, "class_regex", () => rule.pattern)
                    }
                    QQC2.TextField {
                        id: titleText
                        Layout.fillWidth: true
                        text: rule.title
                        placeholderText: qsTr("Any title")
                        Accessible.name: qsTr("Title contains")
                        onEditingFinished: rule.save(titleText, "title_contains", () => rule.title)
                    }
                }
                GridLayout {
                    columns: 3
                    Layout.alignment: Qt.AlignTop
                    FieldLabel { visible: rule.labelled; text: qsTr("Profile") }
                    FieldLabel { visible: rule.labelled; Layout.columnSpan: 2; text: qsTr("Transition") }
                    QQC2.ComboBox {
                        Layout.fillWidth: true
                        Layout.minimumWidth: Kirigami.Units.gridUnit * 9    // fits "Choose a profile"
                        model: root.names
                        currentIndex: root.names.indexOf(rule.profile)
                        displayText: currentIndex < 0 ? qsTr("Choose a profile") : currentText
                        Accessible.name: qsTr("Profile")
                        onActivated: root.editor.rules.update(rule.index, "profile", currentText)
                    }
                    QQC2.ComboBox {
                        model: root.editor.transitions
                        textRole: "label"
                        valueRole: "id"
                        currentIndex: root.editor.transitions.findIndex(t => t.id === rule.transition)
                        Accessible.name: qsTr("Transition")
                        onActivated: root.editor.rules.update(rule.index, "transition", currentValue)
                    }
                    RowLayout {
                        QQC2.ToolButton {
                            icon.name: "arrow-up"
                            enabled: rule.index > 0
                            Accessible.name: qsTr("Move rule up")
                            onClicked: root.editor.rules.move(rule.index, rule.index - 1)
                        }
                        QQC2.ToolButton {
                            icon.name: "arrow-down"
                            enabled: rule.index < rules.count - 1
                            Accessible.name: qsTr("Move rule down")
                            onClicked: root.editor.rules.move(rule.index, rule.index + 1)
                        }
                        QQC2.ToolButton {
                            icon.name: "edit-delete-remove"
                            Accessible.name: qsTr("Remove rule")
                            onClicked: root.editor.rules.remove(rule.index)
                        }
                    }
                }
            }
        }
        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Kirigami.Theme.disabledTextColor
            text: qsTr("The first matching rule wins. A rule with both an application and a title needs both to match. Applications can be names, wildcards such as *konsole*, or regular expressions. Titles are plain text.")
        }
    }
    Panel {
        title: qsTr("Add a rule")
        actions: QQC2.Button { text: qsTr("Pick a window"); icon.name: "crosshairs"; onClicked: root.editor.rules.pickWindow() }
        GridLayout {
            columns: root.columns
            uniformCellWidths: true
            GridLayout {
                columns: 2
                Layout.alignment: Qt.AlignTop
                uniformCellWidths: true
                FieldLabel { text: qsTr("Application") }
                FieldLabel { text: qsTr("Title contains") }
                QQC2.TextField {
                    id: pattern
                    Layout.fillWidth: true
                    placeholderText: qsTr("Such as konsole")
                    Accessible.name: qsTr("New rule application")
                    onAccepted: add.clicked()
                }
                QQC2.TextField {
                    id: title
                    Layout.fillWidth: true
                    placeholderText: qsTr("Optional")
                    Accessible.name: qsTr("New rule title")
                    onAccepted: add.clicked()
                }
            }
            GridLayout {
                columns: 2
                Layout.alignment: Qt.AlignTop
                FieldLabel { Layout.columnSpan: 2; text: qsTr("Profile") }
                QQC2.ComboBox { id: target; Layout.fillWidth: true; model: root.names; Accessible.name: qsTr("New rule profile") }
                QQC2.Button {
                    id: add
                    text: qsTr("Add rule")
                    icon.name: "list-add"
                    enabled: pattern.text.trim() !== "" || title.text.trim() !== ""
                    onClicked: {
                        root.editor.rules.add(pattern.text, title.text, target.currentText);
                        pattern.clear();
                        title.clear();
                    }
                }
            }
        }
    }
    Panel {
        title: qsTr("When no rule matches")
        RowLayout {
            QQC2.ComboBox {
                id: fallback
                Layout.fillWidth: true
                // The first entry keeps whichever profile was chosen last.
                model: [qsTr("Keep the last chosen profile")].concat(root.names)
                currentIndex: root.names.indexOf(root.editor.rules.fallback) + 1
                Accessible.name: qsTr("Profile when no rule matches")
                onActivated: index => root.editor.rules.setFallback(index > 0 ? currentText : "")
            }
        }
    }
    Connections {
        target: root.editor.rules
        function onWindowPicked(name) {
            // Match this application exactly, whatever characters it contains.
            pattern.text = "^" + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$";
        }
    }
}
