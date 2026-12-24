import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// A titled box that groups related settings.
QQC2.Control {
    id: root

    property string title
    // Controls shown at the right of the title.
    property alias actions: actionRow.data
    default property alias content: body.data

    Layout.fillWidth: true
    Layout.alignment: Qt.AlignTop
    padding: Kirigami.Units.largeSpacing * 1.5

    background: Rectangle {
        radius: Kirigami.Units.cornerRadius
        // A little lighter than the page, so text fields still stand out in dark themes.
        color: Qt.alpha("white", Kirigami.ColorUtils.brightnessForColor(Kirigami.Theme.backgroundColor) === Kirigami.ColorUtils.Dark ? 0.04 : 0.6)
        border.color: Kirigami.ColorUtils.linearInterpolation(Kirigami.Theme.backgroundColor, Kirigami.Theme.textColor, 0.15)
    }
    contentItem: ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        RowLayout {
            visible: root.title !== ""
            Kirigami.Heading { Layout.fillWidth: true; level: 3; text: root.title; elide: Text.ElideRight }
            RowLayout { id: actionRow }
        }
        ColumnLayout {
            id: body
            Layout.fillWidth: true
            spacing: Kirigami.Units.largeSpacing
        }
    }
}
