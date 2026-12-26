pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes
import org.kde.kirigami as Kirigami

// The G915 X as seen from above, lit as the profile lights it.
Item {
    id: root

    required property var editor
    // Which keys can be chosen here: "keys", "gkeys" or "" for none.
    property string choosing: "keys"

    readonly property var screen: editor.screen
    // The metal around the keys, in key units.
    readonly property real sideEdge: 0.55
    readonly property real topEdge: 0.3
    readonly property real bottomEdge: 0.3
    readonly property real plateWidth: screen.layoutWidth + 2 * sideEdge
    readonly property real plateHeight: screen.layoutHeight + topEdge + bottomEdge
    readonly property real originX: sideEdge
    readonly property real originY: topEdge - screen.layoutTop
    readonly property real unit: Math.min(width / plateWidth, height / plateHeight)

    // Printed legends that differ from the key's name: the main one, then the one below.
    readonly property var legends: ({
        "`": ["`", "~"], "1": ["1", "!"], "2": ["2", "@"], "3": ["3", "#"], "4": ["4", "$"],
        "5": ["5", "%"], "6": ["6", "^"], "7": ["7", "&"], "8": ["8", "*"], "9": ["9", "("],
        "0": ["0", ")"], "-": ["-", "_"], "=": ["=", "+"], "[": ["[", "{"], "]": ["]", "}"],
        "\\": ["\\", "|"], "#": ["#", "~"], "<": ["<", ">"], ";": [";", ":"], "'": ["'", "\""], ",": [",", "<"], ".": [".", ">"],
        "/": ["/", "?"], F: ["F", "–"], J: ["J", "–"], Bksp: ["←"], Space: ["—"],
        PrtSc: ["PRTSC"], ScrLk: ["SCRLK"], Pause: ["PAUSE"], Home: ["HOME"],
        PgUp: ["PG UP"], PgDn: ["PG DN"], Enter: ["ENTER"], NumEnt: ["ENTER"], NmLk: ["NUM"],
        LGui: ["⊞"], Menu: ["☰"], Up: ["↑"], Down: ["↓"], Left: ["←"], Right: ["→"],
        Num7: ["7", "HOME"], Num8: ["8", "↑"], Num9: ["9", "PG UP"], Num4: ["4", "←"],
        Num5: ["5", "–"], Num6: ["6", "→"], Num1: ["1", "END"], Num2: ["2", "↓"],
        Num3: ["3", "PG DN"], Num0: ["0", "INS"], "Num.": [".", "DEL"]
    })
    // Symbols on the round keys, drawn on a 24 by 24 grid.
    readonly property var symbols: ({
        Prev: "M4 5h2v14h-2zM13 5v14l-7 -7zM20 5v14l-7 -7z",
        Play: "M3 5l9 7l-9 7zM14 5h2.5v14h-2.5zM18.5 5h2.5v14h-2.5z",
        Next: "M4 5l7 7l-7 7zM11 5l7 7l-7 7zM18 5h2v14h-2z",
        Backlight: "M12 8a4 4 0 1 0 0.01 0zM11 1h2v5h-2zM11 18h2v5h-2zM1 11h5v2h-5zM18 11h5v2h-5zM4.2 5.6l1.4 -1.4l3 3l-1.4 1.4zM15.4 16.8l1.4 -1.4l3 3l-1.4 1.4zM18.4 4.2l1.4 1.4l-3 3l-1.4 -1.4zM7.2 15.4l1.4 1.4l-3 3l-1.4 -1.4z",
        Mute: "M3 9h4l5 -4v14l-5 -4h-4zM15.2 8l2.3 2.3l2.3 -2.3l1.2 1.2l-2.3 2.3l2.3 2.3l-1.2 1.2l-2.3 -2.3l-2.3 2.3l-1.2 -1.2l2.3 -2.3l-2.3 -2.3z",
        Logo: "M11 2v5a5 5 0 0 0 0 10v5a10 10 0 0 1 0 -20zM13 10h9v12h-5v-7h-4z"
    })
    readonly property string gameMode: "M10.5 2h3v11h-3zM2 15l7 -3.4v2.6l3 1.6l3 -1.6v-2.6l7 3.4v3l-10 5l-10 -5zM5 15.4l7 3.5l7 -3.5l-2 -1l-5 2.6l-5 -2.6z"

    component Symbol: Shape {
        id: symbol
        property alias path: svg.path
        property alias color: shape.fillColor
        property real size: 24
        anchors.centerIn: parent
        width: 24
        height: 24
        scale: size / 24
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            id: shape
            strokeWidth: -1
            PathSvg { id: svg }
        }
    }

    implicitHeight: width / plateWidth * plateHeight
    activeFocusOnTab: choosing === "keys"
    Keys.enabled: choosing === "keys"
    Keys.onPressed: event => {
        const moves = {
            [Qt.Key_Left]: [-1, 0], [Qt.Key_Right]: [1, 0],
            [Qt.Key_Up]: [0, -1], [Qt.Key_Down]: [0, 1]
        };
        const move = moves[event.key];
        if (move)
            editor.moveSelection(move[0], move[1], (event.modifiers & Qt.ShiftModifier) !== 0);
        else if (event.key === Qt.Key_Escape)
            editor.clearSelection();
        else if (event.matches(StandardKey.SelectAll))
            editor.selectAll();
        else
            return;
        event.accepted = true;
    }

    Rectangle {
        id: plate
        anchors.centerIn: parent
        width: root.unit * root.plateWidth
        height: root.unit * root.plateHeight
        radius: root.unit * 0.18
        border.color: "#08090a"
        gradient: Gradient {
            GradientStop { position: 0; color: "#34373b" }
            GradientStop { position: 0.05; color: "#25282b" }
            GradientStop { position: 1; color: "#17191b" }
        }

        // Brushed metal
        Repeater {
            model: Math.floor(plate.height / 3)
            delegate: Rectangle {
                required property int index
                x: 2
                y: 2 + index * 3
                width: plate.width - 4
                height: 1
                color: Qt.rgba(1, 1, 1, 0.006 + 0.016 * ((index * 7) % 5) / 5)
            }
        }

        // Volume roller, set into the top edge
        Rectangle {
            x: (root.screen.layoutWidth - 3.8 + root.originX) * root.unit
            width: 3.6 * root.unit
            height: 1.1 * root.unit
            color: "#0b0c0d"
            bottomLeftRadius: root.unit * 0.25
            bottomRightRadius: root.unit * 0.25
            border.color: "#3a3e42"
            Rectangle {
                anchors { fill: parent; margins: root.unit * 0.14; topMargin: root.unit * 0.1 }
                radius: root.unit * 0.12
                gradient: Gradient {
                    GradientStop { position: 0; color: "#1a1c1e" }
                    GradientStop { position: 0.4; color: "#5b6066" }
                    GradientStop { position: 0.6; color: "#474b50" }
                    GradientStop { position: 1; color: "#121315" }
                }
                Row {
                    anchors.centerIn: parent
                    spacing: root.unit * 0.075
                    Repeater {
                        model: 30
                        delegate: Rectangle { width: 1; height: root.unit * 0.6; color: "#66000000" }
                    }
                }
            }
        }

        // Caps Lock and Num Lock lights
        Repeater {
            model: ["CAPS LOCK", "NUM LOCK"]
            delegate: Column {
                id: light
                required property string modelData
                required property int index
                x: (13.25 + index * 1.05 + root.originX) * root.unit - width / 2
                y: (root.screen.layoutTop + 0.08 + root.originY) * root.unit
                spacing: root.unit * 0.12
                Text {
                    // Too small to read, and too wide for its place, on a small picture
                    opacity: root.unit >= 28 ? 1 : 0
                    text: light.modelData
                    color: "#9aa0a6"
                    font { pixelSize: Math.max(5, root.unit * 0.13); bold: true }
                }
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: root.unit * 0.12
                    height: width
                    radius: width / 2
                    color: "#4b5055"
                }
            }
        }

        // The game mode key: its light cannot be set
        Rectangle {
            x: (1.25 + 6.55 + root.originX) * root.unit
            y: (root.screen.layoutTop + root.originY) * root.unit
            width: 0.62 * root.unit
            height: width
            radius: width / 2
            color: "#101113"
            border.color: "#4b5055"
            Symbol { path: root.gameMode; color: "#9aa0a6"; size: parent.width * 0.62 }
        }

        Repeater {
            id: caps
            model: root.screen.keys
            delegate: Item {
                id: cap
                required property string name
                required property real keyX
                required property real keyY
                required property real keyW
                required property real keyH
                required property int address
                required property color lit
                required property bool chosen

                readonly property bool isGKey: /^G\d$/.test(name)
                readonly property bool marked: root.choosing === "keys" ? chosen
                    : root.choosing === "gkeys" && address === root.editor.gkeys.current.address
                readonly property string symbol: root.symbols[name] ?? ""
                readonly property var printed: root.legends[name]
                    ?? [name.replace(/^(Num|[LR](?=[A-Z][a-z]))/, "").toUpperCase()]
                readonly property bool logo: name === "Logo"
                readonly property bool round: !logo && (symbol !== "" || keyH < 1)
                readonly property real gap: keyH < 1 ? 0.08 : round ? 0.24 : 0.17
                readonly property real luma: 0.3 * lit.r + 0.59 * lit.g + 0.11 * lit.b
                // Blend dark lighting colors toward gray so the legend stays readable.
                readonly property color legend: Qt.alpha(
                    Qt.tint(lit, Qt.rgba(0.6, 0.62, 0.65, Math.max(0, 1 - luma / 0.25))), strength)

                x: (keyX + root.originX + gap / 2) * root.unit
                y: (keyY + root.originY + gap / 2) * root.unit
                width: (keyW - gap) * root.unit
                height: (keyH - gap) * root.unit
                // Keys that cannot be chosen here step back.
                readonly property real strength: root.choosing === "gkeys" && !isGKey ? 0.3 : 1
                Accessible.role: Accessible.Button
                Accessible.name: name
                Accessible.checked: marked
                Accessible.onPressAction: root.editor.keyClicked(address, false)

                // Light escaping around the key
                Rectangle {
                    visible: !cap.logo
                    anchors { fill: parent; margins: -root.unit * 0.075 }
                    radius: cap.round ? width / 2 : root.unit * 0.2
                    color: Qt.alpha(cap.lit, 0.22 * cap.strength)
                    Rectangle {
                        anchors { fill: parent; margins: root.unit * 0.04 }
                        radius: cap.round ? width / 2 : root.unit * 0.17
                        color: Qt.alpha(cap.lit, 0.5 * cap.strength)
                    }
                }
                Rectangle {
                    visible: !cap.logo
                    anchors.fill: parent
                    radius: cap.round ? width / 2 : root.unit * 0.13
                    border.width: 1
                    border.color: "#0a0b0c"
                    gradient: Gradient {
                        GradientStop { position: 0; color: "#33363a" }
                        GradientStop { position: 0.1; color: "#232528" }
                        GradientStop { position: 1; color: "#191a1c" }
                    }
                }
                Symbol {
                    visible: cap.symbol !== ""
                    path: cap.symbol
                    color: cap.legend
                    size: cap.logo ? root.unit * 0.8 : cap.width * 0.55
                }
                Text {
                    id: main
                    readonly property bool word: text.length > 2 && !/^F\d/.test(text)
                    visible: cap.symbol === ""
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: cap.round ? (parent.height - height) / 2 : root.unit * (word ? 0.12 : 0.05)
                    text: cap.printed[0]
                    textFormat: Text.PlainText
                    color: cap.legend
                    font.weight: Font.DemiBold
                    font.pixelSize: Math.max(5, root.unit * (cap.round ? 0.24 : word ? 0.17 : 0.31))
                    renderType: Text.NativeRendering
                }
                Text {
                    visible: cap.printed.length > 1
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: root.unit * 0.06 }
                    text: cap.printed[1] ?? ""
                    textFormat: Text.PlainText
                    color: cap.legend
                    font.weight: Font.DemiBold
                    font.pixelSize: Math.max(5, root.unit * (text.length > 1 ? 0.15 : 0.25))
                    renderType: Text.NativeRendering
                }
                Rectangle {
                    visible: cap.marked
                    anchors { fill: parent; margins: -3 }
                    radius: cap.round ? width / 2 : root.unit * 0.18
                    color: Qt.alpha(Kirigami.Theme.highlightColor, 0.18)
                    border { width: 2; color: Kirigami.Theme.highlightColor }
                }
            }
        }

        MouseArea {
            id: mouse
            anchors.fill: parent
            property point from
            property bool dragging: false

            function adding(event): bool {
                return (event.modifiers & (Qt.ShiftModifier | Qt.ControlModifier)) !== 0;
            }

            // Counts the gap around a key as part of it.
            function keyAt(mx: real, my: real): int {
                const x = mx / root.unit - root.originX, y = my / root.unit - root.originY;
                for (let i = 0; i < caps.count; ++i) {
                    const c = caps.itemAt(i);
                    if (x >= c.keyX && x <= c.keyX + c.keyW && y >= c.keyY && y <= c.keyY + c.keyH)
                        return c.address;
                }
                return -1;
            }

            onPressed: event => {
                root.forceActiveFocus();
                from = Qt.point(event.x, event.y);
                dragging = false;
            }
            onPositionChanged: event => {
                if (root.choosing === "keys" && Math.hypot(event.x - from.x, event.y - from.y) > 8)
                    dragging = true;
                band.to = Qt.point(event.x, event.y);
            }
            onCanceled: dragging = false
            onReleased: event => {
                if (dragging) {
                    const u = root.unit;
                    root.editor.selectArea(
                        Math.min(from.x, event.x) / u - root.originX, Math.min(from.y, event.y) / u - root.originY,
                        Math.max(from.x, event.x) / u - root.originX, Math.max(from.y, event.y) / u - root.originY,
                        adding(event));
                } else {
                    const address = keyAt(event.x, event.y);
                    if (address >= 0)
                        root.editor.keyClicked(address, adding(event));
                }
                dragging = false;
            }
        }

        Rectangle {
            id: band
            property point to
            visible: mouse.dragging
            x: Math.min(mouse.from.x, to.x)
            y: Math.min(mouse.from.y, to.y)
            width: Math.abs(to.x - mouse.from.x)
            height: Math.abs(to.y - mouse.from.y)
            color: Qt.alpha(Kirigami.Theme.highlightColor, 0.2)
            border.color: Kirigami.Theme.highlightColor
        }
    }
}
