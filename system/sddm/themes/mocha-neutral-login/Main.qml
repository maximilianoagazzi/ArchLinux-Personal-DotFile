import QtQuick 2.15
import SddmComponents 2.0

Rectangle {
    id: root
    width: Screen.width > 0 ? Screen.width : 1280
    height: Screen.height > 0 ? Screen.height : 720
    color: "#151619"

    property color textMain: "#e4e5e8"
    property color textMuted: "#a6a8ae"
    property color accent: "#a994bd"
    property color surface: "#202126"
    property color field: "#191a1e"
    property color border: "#34353b"
    property string feedback: ""
    property int preferredSessionIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
    property bool passwordVisible: false
    property bool keyboardMenuOpen: false
    property string currentLayoutName: "latam"

    TextConstants { id: textConstants }

    Repeater {
        model: sessionModel
        delegate: Item {
            visible: false
            property string sessionLabel: name
            Component.onCompleted: {
                if (sessionLabel.toLowerCase() === "hyprland")
                    root.preferredSessionIndex = index
            }
        }
    }
    // SDDM initializes the keyboard from the X server's active group, which
    // may differ from the first configured XKB layout. Explicitly prefer LatAm.
    Repeater {
        model: keyboard.layouts
        delegate: Item {
            visible: false
            property string shortName: modelData.shortName
            Component.onCompleted: {
                if (shortName.toLowerCase() === "latam")
                    keyboard.currentLayout = index
            }
        }
    }
    Repeater {
        model: keyboard.layouts
        delegate: Item {
            visible: false
            property string layoutShortName: modelData.shortName
            Component.onCompleted: {
                if (index === keyboard.currentLayout)
                    root.currentLayoutName = layoutShortName
            }
            Connections {
                target: keyboard
                function onCurrentLayoutChanged() {
                    if (index === keyboard.currentLayout)
                        root.currentLayoutName = layoutShortName
                }
            }
        }
    }

    function tryLogin() {
        if (password.text.length === 0) {
            password.forceActiveFocus()
            return
        }
        sddm.login(userModel.lastUser || "maxi", password.text, sessionPicker.visible ? sessionPicker.index : preferredSessionIndex)
    }

    function spanishDate() {
        var now = new Date()
        var weekdays = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"]
        var months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
        return weekdays[now.getDay()] + ", " + now.getDate() + " " + months[now.getMonth()]
    }

    gradient: Gradient {
        GradientStop { position: 0.0; color: "#151619" }
        GradientStop { position: 0.58; color: "#211e2a" }
        GradientStop { position: 1.0; color: "#191a1e" }
    }

    // Subtle palette accents; no dependency on or modification of the desktop wallpaper.
    Rectangle {
        width: Math.min(root.width, root.height) * 0.68
        height: width
        radius: width / 2
        color: "transparent"
        border.color: "#169aadc1"
        border.width: 1
        x: root.width * 0.69 - width / 2
        y: -height * 0.38
    }
    Rectangle {
        width: Math.min(root.width, root.height) * 0.50
        height: width
        radius: width / 2
        color: "transparent"
        border.color: "#129aadc1"
        border.width: 1
        x: -width * 0.35
        y: root.height * 0.58
    }

    Column {
        id: loginBlock
        width: Math.min(360, root.width - 48)
        spacing: 14
        anchors.centerIn: parent

        Rectangle {
            width: 126
            height: 126
            radius: width / 2
            clip: true
            anchors.horizontalCenter: parent.horizontalCenter
            color: "#292a30"
            border.color: "#9aadc1"
            border.width: 2

            // Draw a familiar generic person in QML so it does not depend on
            // the greeter's SVG image plugin or an external icon font.
            Rectangle {
                width: 42
                height: 42
                radius: width / 2
                color: "#a994bd"
                anchors.horizontalCenter: parent.horizontalCenter
                y: 27
            }
            Rectangle {
                width: 86
                height: 52
                radius: 26
                color: "#a994bd"
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 13
            }
        }

        Text {
            width: parent.width
            text: userModel.lastUser || "maxi"
            color: textMain
            font.family: "Adwaita Sans"
            font.pixelSize: 24
            font.weight: Font.Medium
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
        }

        PasswordBox {
            id: password
            width: parent.width
            height: 48
            color: field
            borderColor: border
            focusColor: accent
            hoverColor: "#b7bec8"
            textColor: textMain
            font.family: "Adwaita Sans"
            font.pixelSize: 16
            radius: 10
            echoMode: root.passwordVisible ? TextInput.Normal : TextInput.Password
            tooltipEnabled: true
            tooltipText: textConstants.capslockWarning
            tooltipFG: textMain
            tooltipBG: surface
            KeyNavigation.tab: loginButton
            Keys.onPressed: function(event) {
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                    root.tryLogin()
                    event.accepted = true
                }
            }
            Item {
                id: passwordReveal
                width: 36
                height: parent.height
                anchors.right: parent.right
                z: 2
                visible: password.text.length > 0
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 2
                    radius: 7
                    color: field
                }
                Canvas {
                    anchors.centerIn: parent
                    width: 18
                    height: 18
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        ctx.strokeStyle = textMuted
                        ctx.fillStyle = textMuted
                        ctx.lineWidth = 1.6
                        ctx.lineCap = "round"
                        ctx.beginPath()
                        ctx.moveTo(1, 9)
                        ctx.quadraticCurveTo(9, 1, 17, 9)
                        ctx.quadraticCurveTo(9, 17, 1, 9)
                        ctx.stroke()
                        if (root.passwordVisible) {
                            ctx.beginPath()
                            ctx.moveTo(3, 15)
                            ctx.lineTo(15, 3)
                            ctx.stroke()
                        } else {
                            ctx.beginPath()
                            ctx.arc(9, 9, 2.5, 0, Math.PI * 2)
                            ctx.stroke()
                        }
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        root.passwordVisible = !root.passwordVisible
                        password.forceActiveFocus()
                    }
                }
            }
        }

        Rectangle {
            id: loginButton
            width: 142
            height: 42
            radius: 10
            color: loginMouse.containsMouse ? "#34353b" : "#292a30"
            border.color: loginMouse.containsMouse ? accent : border
            anchors.horizontalCenter: parent.horizontalCenter

            Text {
                anchors.centerIn: parent
                text: textConstants.login
                color: textMain
                font.family: "Adwaita Sans"
                font.pixelSize: 14
                font.weight: Font.Medium
            }
            MouseArea {
                id: loginMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.tryLogin()
            }
            Keys.onPressed: function(event) {
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                    root.tryLogin()
                    event.accepted = true
                }
            }
            KeyNavigation.tab: keyboardPill
        }

        Rectangle {
            id: sessionPill
            width: sessionPicker.visible ? 186 : 0
            height: sessionPicker.visible ? 36 : 0
            radius: 9
            color: "#202126"
            border.color: border
            visible: sessionModel.count > 1
            anchors.horizontalCenter: parent.horizontalCenter

            ComboBox {
                id: sessionPicker
                anchors.fill: parent
                anchors.margins: 2
                model: sessionModel
                index: root.preferredSessionIndex
                color: "#202126"
                borderColor: "transparent"
                focusColor: accent
                hoverColor: "#34353b"
                menuColor: "#202126"
                textColor: textMuted
                arrowColor: "#292a30"
                arrowIcon: ""
                font.family: "Adwaita Sans"
                font.pixelSize: 12
                rowDelegate: Text {
                    anchors.fill: parent
                    anchors.margins: 8
                    verticalAlignment: Text.AlignVCenter
                    color: textMain
                    font: sessionPicker.font
                    text: parent.modelItem ? parent.modelItem.name : "Hyprland"
                    elide: Text.ElideRight
                }
                KeyNavigation.tab: keyboardPill
            }
            Item {
                id: sessionArrowSlot
                width: 22
                height: parent.height - 4
                anchors.right: parent.right
                anchors.rightMargin: 2
                anchors.verticalCenter: parent.verticalCenter
                z: 2
                Canvas {
                    width: 14
                    height: 14
                    anchors.centerIn: parent
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        ctx.strokeStyle = accent
                        ctx.lineWidth = 1.8
                        ctx.lineCap = "round"
                        ctx.lineJoin = "round"
                        ctx.beginPath()
                        ctx.moveTo(3, 5)
                        ctx.lineTo(7, 9)
                        ctx.lineTo(11, 5)
                        ctx.stroke()
                    }
                }
            }
        }

        Text {
            id: feedbackText
            width: parent.width
            height: feedback.length ? implicitHeight : 0
            text: feedback
            color: "#d88991"
            font.family: "Adwaita Sans"
            font.pixelSize: 12
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
        }
    }

    // Keyboard layout remains accessible, compact, and defaults from the greeter's
    // system XKB setting (currently latam).
    Rectangle {
        id: keyboardPill
        width: 112
        height: 36
        radius: 9
        color: "#202126"
        border.color: border
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.leftMargin: 28
        anchors.bottomMargin: 24
        focus: true
        KeyNavigation.backtab: loginButton
        Keys.onPressed: function(event) {
            if (event.key === Qt.Key_Up || event.key === Qt.Key_Down
                    || event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                    || event.key === Qt.Key_Space) {
                root.keyboardMenuOpen = !root.keyboardMenuOpen
                event.accepted = true
            } else if (event.key === Qt.Key_Escape && root.keyboardMenuOpen) {
                root.keyboardMenuOpen = false
                event.accepted = true
            }
        }

        Text {
            anchors.left: parent.left
            anchors.leftMargin: 12
            anchors.right: keyboardArrowSlot.left
            anchors.verticalCenter: parent.verticalCenter
            text: root.currentLayoutName
            color: textMain
            font.family: "Adwaita Sans"
            font.pixelSize: 12
            elide: Text.ElideRight
        }
        Item {
            id: keyboardArrowSlot
            width: 22
            height: parent.height - 2
            anchors.right: parent.right
            anchors.rightMargin: 1
            anchors.verticalCenter: parent.verticalCenter
            z: 2
            Canvas {
                width: 14
                height: 14
                anchors.centerIn: parent
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.strokeStyle = accent
                    ctx.lineWidth = 1.8
                    ctx.lineCap = "round"
                    ctx.lineJoin = "round"
                    ctx.beginPath()
                    ctx.moveTo(3, 5)
                    ctx.lineTo(7, 9)
                    ctx.lineTo(11, 5)
                    ctx.stroke()
                }
            }
        }
        MouseArea {
            anchors.fill: parent
            z: 5
            cursorShape: Qt.PointingHandCursor
            onClicked: {
                keyboardPill.forceActiveFocus()
                root.keyboardMenuOpen = !root.keyboardMenuOpen
            }
        }
    }

    // SDDM's ComboBox always anchors its popup below the control. This compact
    // theme-local menu is anchored above the language selector instead.
    Rectangle {
        id: keyboardMenu
        anchors.left: keyboardPill.left
        anchors.bottom: keyboardPill.top
        width: keyboardPill.width
        // This system exposes the two configured choices: latam and us.
        height: 72
        visible: root.keyboardMenuOpen
        z: 20
        color: "#202126"
        border.color: border
        radius: 8
        clip: true

        Column {
            anchors.fill: parent
            Repeater {
                model: keyboard.layouts
                delegate: Rectangle {
                    width: keyboardMenu.width
                    height: 36
                    color: index === keyboard.currentLayout ? "#34353b" : "#202126"

                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.shortName
                        color: textMain
                        font.family: "Adwaita Sans"
                        font.pixelSize: 12
                    }
                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onEntered: parent.color = "#34353b"
                        onExited: parent.color = index === keyboard.currentLayout ? "#34353b" : "#202126"
                        onClicked: {
                            keyboard.currentLayout = index
                            root.keyboardMenuOpen = false
                        }
                    }
                }
            }
        }
    }

    // Left to right: time, date, reboot, power. Actions remain SDDM actions.
    Row {
        id: footerControls
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 28
        anchors.bottomMargin: 24
        spacing: 9

        Rectangle {
            width: timeLabel.implicitWidth + 20
            height: 36
            radius: 9
            color: "#202126"
            border.color: border
            Text {
                id: timeLabel
                anchors.centerIn: parent
                color: textMain
                font.family: "Adwaita Sans"
                font.pixelSize: 13
                text: Qt.formatTime(new Date(), "hh:mm")
            }
        }
        Rectangle {
            width: dateLabel.implicitWidth + 20
            height: 36
            radius: 9
            color: "#202126"
            border.color: border
            Text {
                id: dateLabel
                anchors.centerIn: parent
                color: textMuted
                font.family: "Adwaita Sans"
                font.pixelSize: 12
                text: root.spanishDate()
            }
        }
        Rectangle {
            width: 40
            height: 36
            radius: 9
            color: rebootMouse.containsMouse ? "#34353b" : "#202126"
            border.color: rebootMouse.containsMouse ? accent : border
            Canvas {
                anchors.centerIn: parent
                width: 18
                height: 18
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.strokeStyle = accent
                    ctx.fillStyle = accent
                    ctx.lineWidth = 1.7
                    ctx.lineCap = "round"
                    ctx.lineJoin = "round"
                    ctx.beginPath()
                    ctx.arc(9, 9, 6, 0.25, 5.15)
                    ctx.stroke()
                    ctx.beginPath()
                    ctx.moveTo(12.5, 2.4)
                    ctx.lineTo(17, 2.8)
                    ctx.lineTo(15.2, 6.8)
                    ctx.closePath()
                    ctx.fill()
                }
            }
            MouseArea {
                id: rebootMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: sddm.reboot()
            }
            KeyNavigation.tab: powerButton
            Accessible.name: textConstants.reboot
        }
        Rectangle {
            id: powerButton
            width: 40
            height: 36
            radius: 9
            color: powerMouse.containsMouse ? "#34353b" : "#202126"
            border.color: powerMouse.containsMouse ? "#d88991" : border
            Canvas {
                anchors.centerIn: parent
                width: 18
                height: 18
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.strokeStyle = "#d88991"
                    ctx.lineWidth = 1.8
                    ctx.lineCap = "round"
                    ctx.beginPath()
                    ctx.moveTo(9, 1.5)
                    ctx.lineTo(9, 9)
                    ctx.stroke()
                    ctx.beginPath()
                    ctx.arc(9, 9, 6.2, -Math.PI / 4, 5 * Math.PI / 4, false)
                    ctx.stroke()
                }
            }
            MouseArea {
                id: powerMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: sddm.powerOff()
            }
            KeyNavigation.tab: password
            Accessible.name: textConstants.shutdown
        }
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: timeLabel.text = Qt.formatTime(new Date(), "hh:mm")
    }
    Timer {
        interval: 60000
        running: true
        repeat: true
        onTriggered: dateLabel.text = root.spanishDate()
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            root.feedback = textConstants.loginFailed
            password.text = ""
            password.forceActiveFocus()
        }
        function onLoginSucceeded() {
            root.feedback = textConstants.loginSucceeded
        }
        function onInformationMessage(message) {
            root.feedback = message
        }
    }

    Component.onCompleted: {
        password.forceActiveFocus()
    }
}
