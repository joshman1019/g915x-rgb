pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import G915X

// Names a new profile and chooses what it starts with.
Kirigami.Dialog {
    id: root
    required property var editor
    property string starter

    title: qsTr("New profile")
    preferredWidth: Kirigami.Units.gridUnit * 34
    padding: Kirigami.Units.gridUnit
    standardButtons: Kirigami.Dialog.Cancel
    customFooterActions: Kirigami.Action {
        text: qsTr("Create")
        icon.name: "list-add"
        enabled: field.text.trim() !== ""
        onTriggered: root.create()
    }

    function create(): void {
        if (field.text.trim() === "")
            return;
        editor.addProfile(field.text, starter);
        close();
    }

    onAboutToShow: {
        starter = editor.starters[0].name;
        field.text = editor.freeName(qsTr("New profile"));
    }
    onOpened: {
        field.selectAll();
        field.forceActiveFocus();
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        QQC2.Label { text: qsTr("Name") }
        QQC2.TextField {
            id: field
            Layout.fillWidth: true
            maximumLength: 60
            Accessible.name: qsTr("Name of the new profile")
            onAccepted: root.create()
        }
        QQC2.Label { Layout.topMargin: Kirigami.Units.largeSpacing; text: qsTr("Start with") }
        GridLayout {
            columns: 4
            uniformCellWidths: true
            Layout.fillWidth: true
            Repeater {
                model: root.editor.starters
                delegate: QQC2.Button {
                    id: choice
                    required property var modelData
                    readonly property bool current: root.starter === modelData.name
                    Layout.fillWidth: true
                    checkable: true
                    checked: current
                    Accessible.name: modelData.name
                    onClicked: {
                        root.starter = modelData.name;
                        // Clicking toggles the button; keep it tied to the choice.
                        checked = Qt.binding(() => current);
                    }
                    contentItem: ColumnLayout {
                        Thumbnail {
                            Layout.fillWidth: true
                            Layout.preferredHeight: Kirigami.Units.gridUnit * 2
                            look: choice.modelData.look
                            playing: root.visible && (choice.hovered || choice.current)
                        }
                        QQC2.Label {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: choice.modelData.name
                            font.bold: choice.current
                            elide: Text.ElideRight
                        }
                    }
                }
            }
        }
    }
}
