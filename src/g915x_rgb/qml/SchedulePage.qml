pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: root
    required property var editor
    readonly property var schedule: editor.schedule
    readonly property int unchanged: -1
    readonly property var profiles: [{ text: qsTr("Unchanged"), value: "" }]
        .concat(editor.profiles.map(p => ({ text: p.name, value: p.name })))
    readonly property var levels: [{ text: qsTr("Unchanged"), value: unchanged }]
        .concat([100, 75, 50, 25, 10].map(n => ({ text: qsTr("%1%").arg(n), value: n })))
        .concat([{ text: qsTr("Lights off"), value: 0 }])

    spacing: Kirigami.Units.largeSpacing

    component Choice: QQC2.ComboBox {
        property var value
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        textRole: "text"
        valueRole: "value"
        currentIndex: model.findIndex(option => option.value === value)
    }
    component TimeField: QQC2.TextField {
        Layout.preferredWidth: Kirigami.Units.gridUnit * 5
        horizontalAlignment: Text.AlignHCenter
        inputMethodHints: Qt.ImhTime
        validator: RegularExpressionValidator { regularExpression: /([01]?\d|2[0-3]):[0-5]\d/ }
        Accessible.name: qsTr("Time")
    }
    component Heading: QQC2.Label {
        color: Kirigami.Theme.disabledTextColor
        elide: Text.ElideRight
    }
    component Headings: RowLayout {
        Layout.fillWidth: true
        Heading { Layout.preferredWidth: Kirigami.Units.gridUnit * 5; text: qsTr("Time") }
        Heading { Layout.fillWidth: true; Layout.preferredWidth: 1; text: qsTr("Profile") }
        Heading { Layout.fillWidth: true; Layout.preferredWidth: 1; text: qsTr("Brightness") }
        Item { Layout.preferredWidth: add.implicitWidth }
    }

    Panel {
        title: qsTr("Change by time of day")
        actions: QQC2.Switch {
            text: qsTr("Enabled")
            checked: root.schedule.enabled
            onToggled: root.schedule.setEnabled(checked)
        }
        Headings { visible: rows.count > 0 }
        Repeater {
            id: rows
            // Only the number, so that editing a row keeps it and the focus.
            model: root.schedule.items.length
            delegate: RowLayout {
                id: row
                required property int index
                readonly property var entry: root.schedule.items[index] ?? { time: "", profile: "", brightness: root.unchanged }

                // Save a choice, or show the old one again if nothing would change then.
                function save(choice, name): void {
                    if (!root.schedule.update(index, name, choice.currentValue))
                        choice.currentIndex = Qt.binding(() => choice.model.findIndex(option => option.value === choice.value));
                }

                Layout.fillWidth: true
                TimeField {
                    id: time
                    text: row.entry.time
                    onEditingFinished: {
                        if (text !== row.entry.time)
                            root.schedule.update(row.index, "time", text);
                        text = Qt.binding(() => row.entry.time);
                    }
                }
                Choice {
                    id: profile
                    model: root.profiles
                    value: row.entry.profile
                    Accessible.name: qsTr("Profile")
                    onActivated: row.save(profile, "profile")
                }
                Choice {
                    id: level
                    model: root.levels
                    value: row.entry.brightness
                    displayText: currentIndex < 0 ? qsTr("%1%").arg(value) : currentText
                    Accessible.name: qsTr("Brightness")
                    onActivated: row.save(level, "brightness")
                }
                Item {
                    Layout.preferredWidth: add.implicitWidth
                    implicitHeight: remove.implicitHeight
                    IconButton {
                        id: remove
                        anchors.right: parent.right
                        icon.name: "edit-delete-remove"
                        text: qsTr("Remove")
                        onClicked: root.schedule.remove(row.index)
                    }
                }
            }
        }
        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Kirigami.Theme.disabledTextColor
            text: qsTr("Each change happens once a day, and stays until the next one or until you choose something else. A change missed while the computer was off is made at the next start. App rules still decide the profile for the applications they match.")
        }
    }
    Panel {
        title: qsTr("Add a time")
        Headings {}
        RowLayout {
            Layout.fillWidth: true
            TimeField { id: newTime; text: "22:00" }
            Choice { id: newProfile; model: root.profiles; value: ""; Accessible.name: qsTr("New profile choice") }
            Choice { id: newLevel; model: root.levels; value: root.unchanged; Accessible.name: qsTr("New brightness") }
            QQC2.Button {
                id: add
                objectName: "addTime"
                text: qsTr("Add")
                icon.name: "list-add"
                enabled: newTime.acceptableInput && (newProfile.currentIndex > 0 || newLevel.currentIndex > 0)
                onClicked: if (root.schedule.add(newTime.text, newProfile.currentValue, newLevel.currentValue)) {
                    newProfile.currentIndex = 0;
                    newLevel.currentIndex = 0;
                }
            }
        }
    }
}
