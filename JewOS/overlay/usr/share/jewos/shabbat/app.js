/* JewOS Shabbat kiosk logic — reads window.JEWOS_STATE from state.js */
(function () {
    "use strict";

    var FALLBACK = {
        phase: "weekday", active: false, kind: "none", mode: "kiosk",
        title_he: "בְּרוּכִים הַבָּאִים", title_ru: "Добро пожаловать!",
        holiday: null, holidays: [], parasha: null,
        started_ts: null, ends_ts: null, havdalah_ts: null,
        candle_time: null, havdalah_time: null,
        hebrew: { full_ru: "", full_he: "" },
        city: { key: "jerusalem", ru: "Иерусалим", he: "ירושלים" },
        date_ru: "", weekday_ru: "", message_ru: "Обычный день",
        network_blocked: false, preview: false
    };

    var state = (typeof window !== "undefined" && window.JEWOS_STATE && typeof window.JEWOS_STATE === "object")
        ? window.JEWOS_STATE : FALLBACK;

    function $(id) { return document.getElementById(id); }
    function setText(id, value) {
        var el = $(id);
        if (el) el.textContent = (value === null || value === undefined || value === "") ? "—" : String(value);
    }

    var serverNow = typeof state.now_ts === "number" ? state.now_ts : Date.now() / 1000;
    var localStart = Date.now() / 1000;

    function nowTs() {
        return serverNow + (Date.now() / 1000 - localStart);
    }

    function two(n) { return (n < 10 ? "0" : "") + n; }

    function formatRemaining(sec) {
        sec = Math.max(0, Math.floor(sec));
        var h = Math.floor(sec / 3600);
        var m = Math.floor((sec % 3600) / 60);
        var s = sec % 60;
        return two(h) + ":" + two(m) + ":" + two(s);
    }

    var active = !!state.active;
    var kind = state.kind || (state.phase === "yomtov" ? "yomtov" : "shabbat");
    var endTs = (typeof state.ends_ts === "number") ? state.ends_ts
        : ((typeof state.havdalah_ts === "number") ? state.havdalah_ts : null);
    var startTs = (typeof state.started_ts === "number") ? state.started_ts
        : (endTs !== null ? endTs - 25 * 3600 : null);

    function renderStatic() {
        var isYomTov = state.phase === "yomtov" || kind === "yomtov";
        document.body.classList.toggle("inactive", !active);
        document.body.classList.toggle("preview", !!state.preview);

        // header
        var badge = state.preview ? "ПРЕДПРОСМОТР"
            : (active ? (isYomTov ? "ЙОМ ТОВ" : "ШАББАТ") : "РЕЖИМ ШАББАТА");
        setText("modeBadge", badge);

        var dateLine = [];
        if (state.weekday_ru) dateLine.push(state.weekday_ru.charAt(0).toUpperCase() + state.weekday_ru.slice(1));
        if (state.date_ru) dateLine.push(state.date_ru);
        setText("gregDate", dateLine.join(" · "));

        // hero
        setText("kicker", isYomTov ? "Yom Tov Sameach" : "Shabbat Shalom");
        setText("titleHe", state.title_he || (isYomTov ? "חַג שָׂמֵחַ" : "שַׁבָּת שָׁלוֹם"));
        setText("titleRu", state.title_ru || (isYomTov ? "Хаг самеах!" : "Шаббат шалом!"));

        var hol = state.holiday;
        var line;
        if (active) {
            if (hol && (hol.name_ru || hol.name_he)) {
                line = (hol.name_ru || "") + (hol.name_he ? " · " + hol.name_he : "") +
                    " — пусть праздник будет светлым и радостным";
            } else if (isYomTov) {
                line = "Сегодня Йом Тов — пусть этот день принесёт радость и мир в твой дом";
            } else {
                line = "Пусть этот Шаббат принесёт мир, покой и радость в твой дом";
            }
        } else {
            line = state.message_ru || "Шаббат ещё не наступил — загляни в календарь";
        }
        setText("holidayLine", line);

        // parasha
        var p = state.parasha || null;
        var paraCard = $("parashaCard");
        if (p && (p.ru || p.en || p.he)) {
            if (paraCard) paraCard.style.display = "";
            setText("parashaRu", p.ru || p.en || "");
            setText("parashaHe", p.he || "");
            setText("parashaFooter", "Параша недели · " + (p.ru || p.en || "") + (p.he ? " · " + p.he : ""));
        } else if (active && hol) {
            if (paraCard) paraCard.style.display = "";
            setText("parashaRu", hol.name_ru || "Праздник");
            setText("parashaHe", hol.name_he || "");
            setText("parashaFooter", "JewOS · " + (hol.name_ru || state.title_ru || ""));
        } else {
            if (paraCard) paraCard.style.display = "none";
            setText("parashaFooter", "JewOS · Шаббат шалом");
        }

        // times
        setText("candleTime", state.candle_time || "—");
        setText("havdalahTime", state.havdalah_time || "—");

        // hebrew date
        var h = state.hebrew || {};
        setText("hebFull", h.full_ru || "");
        setText("hebFullHe", h.full_he || "");

        // footer
        setText("cityLabel", (state.city && state.city.ru) || "Иерусалим");
        var note;
        if (!active) {
            note = "Шаббат ещё не наступил";
        } else if (state.network_blocked) {
            note = "Строгий Шаббат · сеть заблокирована до Авдалы";
        } else if (state.preview) {
            note = "Предпросмотр · реальные времена свечей и Авдалы";
        } else {
            note = "Свечи горят · Шаббат шалом";
        }
        setText("statusNote", note);

        if (!active) {
            setText("countLabel", "ДО ШАББАТА");
            setText("countdown", "--:--:--");
            setText("countSub", state.message_ru || "Обычный день");
            if (paraCard) {
                // on weekdays we still show the upcoming parasha
                if (p && (p.ru || p.en || p.he)) {
                    paraCard.style.display = "";
                    setText("parashaRu", p.ru || p.en || "");
                    setText("parashaHe", p.he || "");
                }
            }
        } else {
            setText("countLabel", isYomTov ? "ДО ИСХОДА ПРАЗДНИКА" : "ДО АВДАЛЫ");
            setText("countSub", state.preview ? "Предпросмотр · до Авдалы" : "Осталось до исхода Шаббата");
        }
    }

    function tick() {
        var bar = $("progressBar");
        if (!active || endTs === null) {
            if (bar) bar.style.width = "0%";
            return;
        }
        var now = nowTs();
        var remaining = endTs - now;
        setText("countdown", formatRemaining(remaining));
        if (bar) {
            var total = (startTs !== null && endTs > startTs) ? (endTs - startTs) : 25 * 3600;
            var done = Math.min(1, Math.max(0, (now - (startTs !== null ? startTs : endTs - total)) / total));
            bar.style.width = (done * 100).toFixed(2) + "%";
        }
        if (remaining <= 0) {
            setText("countdown", "00:00:00");
            setText("countSub", "Шаббат завершён · Шавуа тов!");
        }
    }

    renderStatic();
    tick();
    setInterval(tick, 1000);

    // Reload periodically so the page picks up state.js rewritten by the
    // daemon (Shabbat end, mode change, preview toggled, countdown refresh).
    // On file:// pages this is the most reliable way to see updated state.
    var RELOAD_MS = 20000;
    setTimeout(function () {
        try { window.location.reload(); } catch (e) { /* ignore */ }
    }, RELOAD_MS);
})();
