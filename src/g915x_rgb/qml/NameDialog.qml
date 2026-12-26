import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// Asks for a name.
Kirigami.PromptDialog {
    id: root

    property string initial
    property string description
    signal named(string name)

    standardButtons: Kirigami.Dialog.Ok | Kirigami.Dialog.Cancel
    onOpened: {
        field.text = initial;
        field.selectAll();
        field.forceActiveFocus();
    }
    onAccepted: named(field.text)

    QQC2.TextField {
        id: field
        maximumLength: 60
        Accessible.name: root.description
        onAccepted: root.accept()
    }
}
