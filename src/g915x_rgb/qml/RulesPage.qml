pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: root
    required property var editor
    readonly property var names: editor.profiles.map(p => p.name)
    // The empty value leaves the lighting as it is.
    readonly property var profiles: [{ text: qsTr("Unchanged"), value: "" }]
        .concat(names.map(name => ({ text: name, value: name })))
    // The empty value makes the G keys do nothing.
    readonly property var gkeySets: editor.gkeys.sets.map(name => ({ text: name, value: name }))
        .concat([{ text: qsTr("Disabled"), value: "" }])
    // A rule takes one line where there is room, and three where there is not.
    readonly property bool wide: width > Kirigami.Units.gridUnit * 46

    spacing: Kirigami.Units.largeSpacing

    // Only gives lists the height of text fields, so they line up.
    QQC2.TextField { id: reference; visible: false }

    // A control with its name above it; share is its part of the width.
    component Field: ColumnLayout {
        id: field
        property string label
        property bool labelled: true
        property real share: 1
        Layout.fillWidth: true
        Layout.preferredWidth: root.wide ? share : 1
        Layout.alignment: Qt.AlignBottom
        spacing: Kirigami.Units.smallSpacing
        QQC2.Label {
            visible: field.labelled
            Layout.fillWidth: true
            text: field.label
            color: Kirigami.Theme.disabledTextColor
            elide: Text.ElideRight
        }
    }

    component Choice: QQC2.ComboBox {
        property string value
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: reference.implicitHeight
        textRole: "text"
        valueRole: "value"
        currentIndex: model.findIndex(option => option.value === value)
    }

    component Hint: QQC2.Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: Kirigami.Theme.disabledTextColor
    }

    component TransitionChoice: Choice {
        model: root.editor.transitions.map(t => ({ text: t.label, value: t.id }))
    }

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        visible: root.editor.rules.enabled && root.editor.status.auto_switch === false
        type: Kirigami.MessageType.Information
        text: qsTr("Switching by application needs KDE Plasma, Hyprland or Sway.")
    }
    Panel {
        title: qsTr("Switch by application")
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
                required property string gkeys
                required property int index
                // Above the first rule, or every rule when each takes several lines.
                readonly property bool labelled: index === 0 || !root.wide

                // Save a field, or show the old value again if it cannot be empty.
                function save(field, name, value) {
                    if (field.text !== value() && !root.editor.rules.update(index, name, field.text))
                        field.text = Qt.binding(value);
                }

                columns: root.wide ? 6 : 2
                uniformCellWidths: !root.wide
                Layout.fillWidth: true
                Layout.bottomMargin: root.wide ? 0 : Kirigami.Units.largeSpacing
                Field {
                    label: qsTr("Application")
                    labelled: rule.labelled
                    share: 5
                    QQC2.TextField {
                        id: application
                        Layout.fillWidth: true
                        text: rule.pattern
                        placeholderText: qsTr("Any application")
                        Accessible.name: qsTr("Application")
                        onEditingFinished: rule.save(application, "class_regex", () => rule.pattern)
                    }
                }
                Field {
                    label: qsTr("Title contains")
                    labelled: rule.labelled
                    share: 4
                    QQC2.TextField {
                        id: titleText
                        Layout.fillWidth: true
                        text: rule.title
                        placeholderText: qsTr("Any title")
                        Accessible.name: qsTr("Title contains")
                        onEditingFinished: rule.save(titleText, "title_contains", () => rule.title)
                    }
                }
                Field {
                    label: qsTr("Profile")
                    labelled: rule.labelled
                    share: 4
                    Choice {
                        model: root.profiles
                        value: rule.profile
                        displayText: currentIndex < 0 ? qsTr("Choose a profile") : currentText
                        Accessible.name: qsTr("Profile")
                        onActivated: root.editor.rules.update(rule.index, "profile", currentValue)
                    }
                }
                Field {
                    label: qsTr("G keys")
                    labelled: rule.labelled
                    share: 3
                    Choice {
                        model: root.gkeySets
                        value: rule.gkeys
                        Accessible.name: qsTr("G keys")
                        onActivated: root.editor.rules.update(rule.index, "gkeys", currentValue)
                    }
                }
                Field {
                    label: qsTr("Transition")
                    labelled: rule.labelled
                    share: 3
                    TransitionChoice {
                        enabled: rule.profile !== ""
                        value: rule.transition
                        Accessible.name: qsTr("Transition")
                        onActivated: root.editor.rules.update(rule.index, "transition", currentValue)
                    }
                }
                RowLayout {
                    Layout.alignment: Qt.AlignRight | Qt.AlignBottom
                    spacing: 0
                    IconButton {
                        icon.name: "arrow-up"
                        enabled: rule.index > 0
                        text: qsTr("Move rule up")
                        onClicked: root.editor.rules.move(rule.index, rule.index - 1)
                    }
                    IconButton {
                        icon.name: "arrow-down"
                        enabled: rule.index < rules.count - 1
                        text: qsTr("Move rule down")
                        onClicked: root.editor.rules.move(rule.index, rule.index + 1)
                    }
                    IconButton {
                        icon.name: "edit-delete-remove"
                        text: qsTr("Remove rule")
                        onClicked: root.editor.rules.remove(rule.index)
                    }
                }
            }
        }
        Hint { text: qsTr("The first matching rule wins. A rule with both an application and a title needs both to match. It can change the profile, the G keys or both. The transition plays when switching to the rule's profile.") }
        Hint { text: qsTr("The application is the program that owns the window. For a program running in a terminal, enter the terminal, such as konsole, and part of the window title. Applications can be names, wildcards such as *konsole*, or regular expressions. Titles are plain text.") }
    }
    Panel {
        title: qsTr("Add a rule")
        actions: QQC2.Button { text: qsTr("Pick a window"); icon.name: "crosshairs"; onClicked: root.editor.rules.pickWindow() }
        GridLayout {
            columns: root.wide ? 5 : 2
            uniformCellWidths: !root.wide
            Layout.fillWidth: true
            Field {
                label: qsTr("Application")
                share: 5
                QQC2.TextField {
                    id: pattern
                    Layout.fillWidth: true
                    placeholderText: qsTr("Such as konsole")
                    Accessible.name: qsTr("New rule application")
                    onAccepted: add.clicked()
                }
            }
            Field {
                label: qsTr("Title contains")
                share: 4
                QQC2.TextField {
                    id: title
                    Layout.fillWidth: true
                    placeholderText: qsTr("Optional")
                    Accessible.name: qsTr("New rule title")
                    onAccepted: add.clicked()
                }
            }
            Field {
                label: qsTr("Profile")
                share: 4
                Choice {
                    id: target
                    model: root.profiles
                    currentIndex: 1
                    Accessible.name: qsTr("New rule profile")
                }
            }
            Field {
                label: qsTr("G keys")
                share: 3
                Choice {
                    id: targetSet
                    model: root.gkeySets
                    currentIndex: 0
                    Accessible.name: qsTr("New rule G keys")
                }
            }
            QQC2.Button {
                id: add
                Layout.alignment: Qt.AlignRight | Qt.AlignBottom
                Layout.columnSpan: root.wide ? 1 : 2
                text: qsTr("Add rule")
                icon.name: "list-add"
                enabled: pattern.text.trim() !== "" || title.text.trim() !== ""
                onClicked: {
                    root.editor.rules.add(pattern.text, title.text, target.currentValue, targetSet.currentValue);
                    pattern.clear();
                    title.clear();
                    pickedTitle.text = "";
                }
            }
        }
        Hint {
            visible: pickedTitle.text !== ""
            text: qsTr("Title of the picked window. To match only windows like it, copy a part that stays the same into Title contains.")
        }
        Kirigami.SelectableLabel {
            id: pickedTitle
            visible: text !== ""
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            Accessible.name: qsTr("Title of the picked window")
        }
    }
    Panel {
        title: qsTr("When no rule matches")
        RowLayout {
            Field {
                label: qsTr("Profile")
                share: 3
                Choice {
                    model: [{ text: qsTr("Keep the last chosen profile"), value: "" }].concat(root.profiles.slice(1))
                    value: root.editor.rules.fallback
                    Accessible.name: qsTr("Profile when no rule matches")
                    onActivated: root.editor.rules.setFallback(currentValue)
                }
            }
            Field {
                label: qsTr("Transition")
                TransitionChoice {
                    value: root.editor.rules.fallbackTransition
                    Accessible.name: qsTr("Transition when no rule matches")
                    onActivated: root.editor.rules.setFallbackTransition(currentValue)
                }
            }
        }
    }
    Connections {
        target: root.editor.rules
        function onWindowPicked(name, windowTitle) {
            // Match this application exactly, whatever characters it contains.
            pattern.text = "^" + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$";
            pickedTitle.text = windowTitle;
        }
    }
}
