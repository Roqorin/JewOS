/*
 * JewOS Hebrew Calendar — Plasma 6 applet.
 * Compact panel view: star, Hebrew day + month, active-indicator dot.
 * Popup: today's Hebrew date, Shabbat times & parasha, month grid with
 * holiday markers, month navigation and upcoming holidays.
 * Data comes from /usr/local/bin/jewos-hebrew via the executable engine.
 */
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    // ---- palette ---------------------------------------------------------
    readonly property color gold: "#F5D77A"
    readonly property color goldSoft: "#FFE9A8"
    readonly property color navy: "#071632"
    readonly property color navyDeep: "#040B1E"
    readonly property color navyCard: "#0B1D40"
    readonly property color blue: "#1E6BFF"
    readonly property color blueSoft: "#7AB6FF"
    readonly property color ink: "#F7FAFF"
    readonly property color inkDim: "#9FB6E0"
    readonly property color sat: "#F5D77A"

    // ---- data ------------------------------------------------------------
    property var payload: null
    property var month: null
    property var cells: []
    property string loadError: ""
    property bool everLoaded: false
    property int monthOffset: 0
    property string execSource: ""

    readonly property var hebrew: payload ? payload.hebrew : ({})
    readonly property var state: payload ? payload.state : ({})
    readonly property var shabbat: payload ? payload.shabbat : ({})
    readonly property var parasha: payload ? payload.parasha : null
    readonly property var upcoming: payload ? (payload.upcoming || []) : []
    readonly property var todayHolidays: payload ? (payload.holidays_today || []) : []

    readonly property string hebDayShort: hebrew.day_he || "…"
    readonly property string hebMonthShort: hebrew.month_ru ? hebrew.month_ru.toLowerCase() : "…"
    readonly property string weekdayRu: payload ? payload.weekday_ru : ""
    readonly property string dateRu: payload ? payload.date_ru : ""
    readonly property bool isActive: !!(state && state.active)
    readonly property string phase: state && state.phase ? state.phase : "weekday"
    readonly property string parashaRu: parasha ? (parasha.ru || parasha.en || parasha.he || "") : ""
    readonly property string parashaHe: parasha ? (parasha.he || "") : ""
    readonly property string candleTime: (isActive ? state.candle_time : shabbat.candle_time) || "—"
    readonly property string havdalahTime: (isActive ? state.havdalah_time : shabbat.havdalah_time) || "—"
    readonly property bool strictBlocked: !!(state && state.network_blocked)

    function dayNumber(iso) {
        if (!iso || iso.length < 10) return "";
        var n = parseInt(iso.substring(8, 10), 10);
        return isNaN(n) ? "" : "" + n;
    }

    function buildCells(m) {
        var out = [];
        if (!m) return out;
        // is_today in the grid is only meaningful for the current month
        var showToday = (m.offset || 0) === 0;
        var weeks = m.weeks || [];
        for (var w = 0; w < weeks.length; w++) {
            var week = weeks[w] || [];
            for (var d = 0; d < week.length; d++) {
                var c = week[d];
                if (!c) {
                    out.push({ empty: true, emptyCell: true, greg: "", hev: "", hebrewDay: "", is_today: false,
                               is_shabbat: false, hasHoliday: false, holidayColor: "transparent",
                               todayRing: false, cellDate: "" });
                    continue;
                }
                var hol = c.holidays || [];
                var top = null;
                for (var k = 0; k < hol.length; k++) {
                    if (hol[k].kind !== "rosh_chodesh") { top = hol[k]; break; }
                }
                var isRosh = !!c.rosh_chodesh;
                var color = "transparent";
                if (top) {
                    if (top.kind === "chag") color = root.gold;
                    else if (top.kind === "fast") color = "#C99BFF";
                    else if (top.kind === "modern") color = "#64C8FF";
                    else if (top.kind === "minor") color = "#5FE0B0";
                    else color = "#FFB86B";
                } else if (isRosh) {
                    color = "#9FC6FF";
                }
                out.push({
                    empty: false,
                    emptyCell: false,
                    greg: dayNumber(c.date),
                    hev: "" + c.day,
                    hebrewDay: c.day,
                    date: c.date,
                    is_today: showToday && !!c.is_today,
                    is_shabbat: !!c.is_shabbat,
                    hasHoliday: top !== null || isRosh,
                    holidayColor: color,
                    holidayTop: top,
                    roshChodesh: isRosh,
                    cellDate: c.date
                });
            }
        }
        while (out.length < 42) {
            out.push({ empty: true, emptyCell: true, greg: "", hev: "", hebrewDay: "", is_today: false,
                       is_shabbat: false, hasHoliday: false, holidayColor: "transparent",
                       todayRing: false, cellDate: "" });
        }
        return out.slice(0, 42);
    }

    function handleOutput(data) {
        var code = data["exit code"];
        if (code !== 0 && code !== undefined) {
            loadError = (data["stderr"] || "").trim() || ("Ошибка jewos-hebrew (код " + code + ")");
            return;
        }
        try {
            var p = JSON.parse(data["stdout"]);
            if (!p || !p.ok) {
                loadError = "Пустой ответ календаря";
                return;
            }
            payload = p;
            month = p.month || null;
            cells = buildCells(month);
            loadError = "";
            everLoaded = true;
        } catch (e) {
            loadError = "Не удалось разобрать календарь: " + e;
        }
    }

    function reload(offset) {
        monthOffset = offset || 0;
        // the trailing shell comment makes every command string unique, which
        // forces the executable DataSource to run again for the same month
        execSource = "/usr/local/bin/jewos-hebrew --month-offset " + monthOffset + " # " + Date.now();
    }

    function shiftMonth(delta) {
        reload(monthOffset + delta);
    }

    function holidaysLine() {
        if (!todayHolidays || todayHolidays.length === 0) return "";
        var parts = [];
        for (var i = 0; i < todayHolidays.length; i++) parts.push(todayHolidays[i].name_ru);
        return parts.join(" · ");
    }

    function subtitleText() {
        if (!payload) return "Загрузка еврейского календаря…";
        var lines = [];
        if (holidaysLine()) lines.push("Сегодня: " + holidaysLine());
        if (isActive) {
            lines.push((state.title_ru || "Шаббат") + " · Авдала в " + havdalahTime);
            lines.push(state.message_ru || "");
        } else {
            var sh = shabbat || {};
            var para = parasha ? (" · " + parashaRu) : "";
            lines.push("Шаббат " + (sh.date_ru || sh.date || "") + ": свечи " + candleTime + ", Авдала " + havdalahTime + para);
            if (state && state.message_ru) lines.push(state.message_ru);
        }
        return lines.join("\n");
    }

    compactRepresentation: compactItem
    preferredRepresentation: compactItem
    toolTipMainText: "Еврейский календарь JewOS"
    toolTipSubText: subtitleText()
    hideOnWindowDeactivate: false

    P5Support.DataSource {
        id: jewosSource
        engine: "executable"
        connectedSources: root.execSource !== "" ? [root.execSource] : []
        interval: 60000
        onNewData: (source, data) => root.handleOutput(data)
    }

    Component.onCompleted: root.reload(0)

    // =====================================================================
    // Compact representation (panel)
    // =====================================================================
    compactRepresentation: Item {
        id: compactRoot
        implicitWidth: compactRow.implicitWidth + 20
        implicitHeight: compactRow.implicitHeight + 8
        Layout.fillHeight: true
        Layout.preferredWidth: implicitWidth
        Layout.minimumWidth: implicitWidth
        Layout.maximumWidth: implicitWidth

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            onClicked: root.expanded = !root.expanded
        }

        RowLayout {
            id: compactRow
            anchors.centerIn: parent
            spacing: 6

                Image {
                    source: "file:///usr/share/jewos/branding/jewos-icon.svg"
                    sourceSize.width: 24
                    sourceSize.height: 24
                    Layout.preferredWidth: 22
                    Layout.preferredHeight: 22
                    fillMode: Image.PreserveAspectFit
                    smooth: true
                }

                ColumnLayout {
                    spacing: -2
                    Layout.alignment: Qt.AlignVCenter

                    RowLayout {
                        spacing: 4
                        Text {
                            text: root.everLoaded ? (root.hebDayShort + " " + root.hebMonthShort) : "Календарь"
                            color: root.isActive ? root.gold : Kirigami.Theme.textColor
                            font.pixelSize: 11
                            font.bold: true
                        }
                        Rectangle {
                            visible: root.isActive
                            width: 6
                            height: 6
                            radius: 3
                            color: root.gold
                            Layout.alignment: Qt.AlignVCenter
                        }
                    }
                    Text {
                        text: root.everLoaded ? (root.hebrew.full_he || "") : "загрузка…"
                        color: Kirigami.Theme.textColor
                        opacity: 0.72
                        font.pixelSize: 9
                    }
                }
            }
        }
    }

    // =====================================================================
    // Full representation (popup)
    // =====================================================================
    fullRepresentation: Item {
        id: popupRoot
        Layout.preferredWidth: 480
        Layout.preferredHeight: 600
        Layout.minimumWidth: 480
        Layout.maximumWidth: 480
        Layout.minimumHeight: 600
        Layout.maximumHeight: 600

        Rectangle {
            id: card
            anchors.fill: parent
            anchors.margins: 2
            radius: 16
            color: root.navy
            border.width: 1
            border.color: "#24509A"

            // soft top glow
            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                height: 96
                radius: 16
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#163B82" }
                    GradientStop { position: 1.0; color: root.navy }
                }
                opacity: 0.85
            }

            // thin gold accent at the very top
            Rectangle {
                anchors.top: parent.top
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.topMargin: 1
                width: parent.width * 0.42
                height: 2
                radius: 1
                color: root.gold
                opacity: 0.85
            }

            ColumnLayout {
                id: mainCol
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 18
                anchors.topMargin: 14
                anchors.bottomMargin: 14
                spacing: 8

                // ---------- header ----------
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Image {
                        source: "file:///usr/share/jewos/branding/star-white.svg"
                        sourceSize.width: 48
                        sourceSize.height: 48
                        Layout.preferredWidth: 46
                        Layout.preferredHeight: 46
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0

                        Text {
                            text: "ЕВРЕЙСКИЙ КАЛЕНДАРЬ"
                            color: root.gold
                            font.pixelSize: 10
                            font.bold: true
                            font.letterSpacing: 1.3
                        }
                        Text {
                            text: root.month ? root.month.title_ru : "Загрузка…"
                            color: root.ink
                            font.pixelSize: 23
                            font.bold: true
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            text: root.month ? root.month.title_he : ""
                            color: root.goldSoft
                            font.pixelSize: 15
                        }
                    }

                    ColumnLayout {
                        spacing: 0
                        Layout.alignment: Qt.AlignTop

                        Text {
                            text: root.everLoaded ? (root.hebrew.day || "") : "…"
                            color: root.ink
                            font.pixelSize: 30
                            font.bold: true
                            Layout.alignment: Qt.AlignRight
                        }
                        Text {
                            text: root.weekdayRu
                            color: root.inkDim
                            font.pixelSize: 11
                            Layout.alignment: Qt.AlignRight
                        }
                    }
                }

                // ---------- today strip ----------
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 36
                    radius: 9
                    color: "#0E2450"
                    border.width: 1
                    border.color: "#1B3A73"

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 8
                        spacing: 8

                        Rectangle {
                            width: 8
                            height: 8
                            radius: 4
                            color: root.isActive ? root.gold : root.blueSoft
                        }
                        Text {
                            text: "Сегодня"
                            color: root.inkDim
                            font.pixelSize: 11
                        }
                        Text {
                            text: root.payload ? (root.hebrew.full_ru || "") : "…"
                            color: root.ink
                            font.pixelSize: 12
                            font.bold: true
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            visible: root.todayHolidays.length > 0
                            text: root.holidaysLine()
                            color: root.gold
                            font.pixelSize: 10
                            font.bold: true
                            elide: Text.ElideRight
                            Layout.maximumWidth: 190
                            horizontalAlignment: Text.AlignRight
                        }
                    }
                }

                // ---------- Shabbat / holiday card ----------
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 94
                    radius: 11
                    color: root.navyCard
                    border.width: 1
                    border.color: root.isActive ? root.gold : "#1D4280"

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        anchors.topMargin: 9
                        anchors.bottomMargin: 8
                        spacing: 5

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Rectangle {
                                visible: root.isActive
                                radius: 7
                                color: root.gold
                                implicitWidth: activeChip.implicitWidth + 12
                                implicitHeight: 18
                                Text {
                                    id: activeChip
                                    anchors.centerIn: parent
                                    text: root.phase === "yomtov" ? "ЙОМ ТОВ" : "ШАББАТ"
                                    color: root.navyDeep
                                    font.pixelSize: 9
                                    font.bold: true
                                }
                            }
                            Text {
                                text: root.isActive
                                      ? (root.state.title_ru || "Шаббат шалом!")
                                      : (root.phase === "erev" ? "Шаббат на подходе" : "Ближайший Шаббат")
                                color: root.gold
                                font.pixelSize: 12
                                font.bold: true
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                            Text {
                                visible: root.parashaRu !== ""
                                text: root.parashaRu + (root.parashaHe ? "  ·  " + root.parashaHe : "")
                                color: root.goldSoft
                                font.pixelSize: 11
                                elide: Text.ElideRight
                                Layout.maximumWidth: 220
                                horizontalAlignment: Text.AlignRight
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 0

                            ColumnLayout {
                                spacing: -1
                                Text {
                                    text: "СВЕЧИ"
                                    color: root.inkDim
                                    font.pixelSize: 9
                                    font.bold: true
                                    font.letterSpacing: 0.8
                                }
                                Text {
                                    text: root.candleTime
                                    color: root.ink
                                    font.pixelSize: 18
                                    font.bold: true
                                }
                            }

                            Rectangle {
                                Layout.preferredWidth: 1
                                Layout.preferredHeight: 28
                                Layout.leftMargin: 18
                                Layout.rightMargin: 18
                                color: "#22457F"
                            }

                            ColumnLayout {
                                spacing: -1
                                Text {
                                    text: "АВДАЛА"
                                    color: root.inkDim
                                    font.pixelSize: 9
                                    font.bold: true
                                    font.letterSpacing: 0.8
                                }
                                Text {
                                    text: root.havdalahTime
                                    color: root.ink
                                    font.pixelSize: 18
                                    font.bold: true
                                }
                            }

                            Item { Layout.fillWidth: true }

                            ColumnLayout {
                                spacing: 0
                                Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                                Text {
                                    text: root.isActive
                                          ? (root.phase === "yomtov" ? "Йом Тов" : "Шаббат идёт")
                                          : (root.shabbat && root.shabbat.date_ru ? root.shabbat.date_ru : "")
                                    color: root.blueSoft
                                    font.pixelSize: 11
                                    font.bold: true
                                    Layout.alignment: Qt.AlignRight
                                }
                                Text {
                                    text: root.isActive ? "до Авдалы" : "параша недели"
                                    color: root.inkDim
                                    font.pixelSize: 9
                                    Layout.alignment: Qt.AlignRight
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            text: root.loadError !== ""
                                  ? root.loadError
                                  : (root.state && root.state.message_ru ? root.state.message_ru : "")
                            color: root.loadError !== "" ? "#FF9AA7" : root.inkDim
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                    }
                }

                // ---------- weekday headers ----------
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 2
                    spacing: 0
                    Repeater {
                        model: ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"]
                        Item {
                            required property string modelData
                            required property int index
                            Layout.fillWidth: true
                            Layout.preferredHeight: 16
                            Text {
                                anchors.centerIn: parent
                                text: parent.modelData
                                color: parent.index === 6 ? root.sat : root.inkDim
                                font.pixelSize: 10
                                font.bold: parent.index === 6
                            }
                        }
                    }
                }

                // ---------- calendar grid ----------
                Grid {
                    id: calGrid
                    Layout.fillWidth: true
                    Layout.preferredHeight: 6 * 34 + 5 * 3
                    columns: 7
                    rows: 6
                    columnSpacing: 0
                    rowSpacing: 3

                    Repeater {
                        model: root.cells
                        Rectangle {
                            id: dayCell
                            required property var modelData
                            width: calGrid.width / 7
                            height: 34
                            radius: 8
                            color: modelData.empty ? "transparent"
                                   : (modelData.is_today ? root.blue
                                      : (modelData.is_shabbat ? "#0D2148" : "transparent"))
                            border.width: modelData.is_today ? 1 : 0
                            border.color: root.gold
                            opacity: modelData.empty ? 0.0 : 1.0
                            scale: dayMouse.containsMouse && !modelData.empty ? 1.04 : 1.0
                            Behavior on scale { NumberAnimation { duration: 90 } }

                            MouseArea {
                                id: dayMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                enabled: !dayCell.modelData.empty
                            }

                            Column {
                                anchors.centerIn: parent
                                spacing: -3

                                Text {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: dayCell.modelData.greg || ""
                                    color: dayCell.modelData.is_today ? "#FFFFFF"
                                           : (dayCell.modelData.is_shabbat ? root.gold : root.ink)
                                    font.pixelSize: 14
                                    font.bold: dayCell.modelData.is_today || dayCell.modelData.is_shabbat
                                }
                                Text {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: dayCell.modelData.hev || ""
                                    color: dayCell.modelData.is_today ? root.goldSoft : root.inkDim
                                    font.pixelSize: 9
                                }
                            }

                            // holiday / Rosh Chodesh marker
                            Rectangle {
                                visible: !dayCell.modelData.empty && dayCell.modelData.hasHoliday
                                width: 5
                                height: 5
                                radius: 3
                                color: dayCell.modelData.is_today ? root.gold : dayCell.modelData.holidayColor
                                anchors.top: parent.top
                                anchors.right: parent.right
                                anchors.topMargin: 3
                                anchors.rightMargin: 5
                            }
                        }
                    }
                }

                // ---------- legend ----------
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Repeater {
                        model: [
                            { c: root.gold, t: "праздник" },
                            { c: "#C99BFF", t: "пост" },
                            { c: "#64C8FF", t: "израильский" },
                            { c: "#5FE0B0", t: "малый" },
                            { c: "#9FC6FF", t: "Рош Ходеш" }
                        ]
                        RowLayout {
                            required property var modelData
                            spacing: 4
                            Rectangle { width: 6; height: 6; radius: 3; color: parent.modelData.c }
                            Text { text: parent.modelData.t; color: root.inkDim; font.pixelSize: 9 }
                        }
                    }
                    Item { Layout.fillWidth: true }
                }

                // ---------- navigation ----------
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Rectangle {
                        width: 34; height: 28; radius: 8
                        color: prevMouse.containsMouse ? "#17386E" : "#0E2450"
                        border.width: 1; border.color: "#22457F"
                        Text { anchors.centerIn: parent; text: "‹"; color: root.ink; font.pixelSize: 20; font.bold: true; anchors.verticalCenterOffset: -1 }
                        MouseArea { id: prevMouse; anchors.fill: parent; hoverEnabled: true; onClicked: root.shiftMonth(-1) }
                    }
                    Rectangle {
                        width: 98; height: 28; radius: 8
                        color: todayMouse.containsMouse ? "#17386E" : "#0E2450"
                        border.width: 1; border.color: "#22457F"
                        Text { anchors.centerIn: parent; text: "Сегодня"; color: root.ink; font.pixelSize: 11; font.bold: true }
                        MouseArea { id: todayMouse; anchors.fill: parent; hoverEnabled: true; onClicked: root.reload(0) }
                    }
                    Rectangle {
                        width: 34; height: 28; radius: 8
                        color: nextMouse.containsMouse ? "#17386E" : "#0E2450"
                        border.width: 1; border.color: "#22457F"
                        Text { anchors.centerIn: parent; text: "›"; color: root.ink; font.pixelSize: 20; font.bold: true; anchors.verticalCenterOffset: -1 }
                        MouseArea { id: nextMouse; anchors.fill: parent; hoverEnabled: true; onClicked: root.shiftMonth(1) }
                    }

                    Item { Layout.fillWidth: true }

                    Text {
                        text: root.month ? (root.month.month_he + " " + (root.month.year || "")) : ""
                        color: root.goldSoft
                        font.pixelSize: 12
                    }
                }

                // ---------- upcoming ----------
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    visible: root.upcoming.length > 0

                    Text {
                        text: "ВПЕРЕДИ"
                        color: root.inkDim
                        font.pixelSize: 9
                        font.bold: true
                        font.letterSpacing: 1.0
                    }

                    Repeater {
                        model: root.upcoming.slice(0, 4)
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 8
                            Rectangle {
                                width: 5; height: 5; radius: 3
                                color: parent.modelData.kind === "chag" ? root.gold
                                       : (parent.modelData.kind === "fast" ? "#C99BFF"
                                          : (parent.modelData.kind === "modern" ? "#64C8FF" : "#5FE0B0"))
                            }
                            Text {
                                text: parent.modelData.date_ru
                                color: root.goldSoft
                                font.pixelSize: 10
                                Layout.preferredWidth: 112
                                elide: Text.ElideRight
                            }
                            Text {
                                text: parent.modelData.name_ru
                                color: root.ink
                                font.pixelSize: 10
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                            Text {
                                text: parent.modelData.days_until === 0 ? "сегодня"
                                      : (parent.modelData.days_until === 1 ? "завтра" : ("через " + parent.modelData.days_until + " дн."))
                                color: root.inkDim
                                font.pixelSize: 9
                            }
                        }
                    }
                }

                Item { Layout.fillHeight: true }
            }
        }
    }
}
