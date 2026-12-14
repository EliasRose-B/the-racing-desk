/* THE RACING DESK — Front-end behaviour
 *
 * 1. Papers open as panels on top of the desk (no new page).
 * 2. The Ami panel sends messages to /api/chat and shows her replies.
 */


/* ---------- 0. SIGNED-IN USER ---------- */

// Like fetch(), but if the server says we're not signed in, go to the login page
async function apiFetch(url, options) {
    const response = await fetch(url, options);
    if (response.status === 401) {
        window.location.href = "/login";
        throw new Error("Please sign in.");
    }
    return response;
}

async function loadUser() {
    try {
        const response = await apiFetch("/api/me");
        const data = await response.json();
        const name = data.user.display_name;
        NOTES_KEY = "racingDeskNotes:" + data.user.username;   // each account gets its own notebook
        if (data.limits && data.limits.question_chars) {
            chatInput.maxLength = data.limits.question_chars;    // the server decides the limit
            questionsLeftToday = data.limits.questions_left_today;
            updateChatCount();
        }
        showPlan(data.plan, data.limits);
        loadVoiceSetting(data.user.username);                  // ...and its own voice setting

        document.getElementById("desk-greeting").textContent = "Good day, " + name + ". Welcome to your desk.";
        document.getElementById("signed-in-as").textContent = name.toUpperCase();
    } catch (error) {
        /* apiFetch already sends us to the login page if needed */
    }
}

// The plan badge in the header and the "Your plan" row in Settings
function showPlan(plan, limits) {
    if (!plan || !limits) return;
    document.getElementById("plan-badge").textContent = plan.name.toUpperCase() + " PLAN";
    document.getElementById("plan-name").textContent = plan.name;
    document.getElementById("plan-summary").textContent =
        limits.questions_per_day.toLocaleString("en-US") + " questions to Ami a day, up to " +
        limits.question_chars.toLocaleString("en-US") + " characters each. " + (limits.all_race_days ? "Every race day in the calendar." : "The latest race day only.");
}

document.getElementById("logout-button").addEventListener("click", async function () {
    await fetch("/api/logout", { method: "POST" });
    window.location.href = "/login";
});


/* ---------- 1. OPENING AND CLOSING PANELS ---------- */

function openPanel(id) {
    const panel = document.getElementById(id);
    if (!panel) return;

    closePanels();                      // only one paper open at a time
    panel.hidden = false;
    document.body.classList.add("panel-open");

    // If this is Ami's panel, put the cursor in the message box
    if (id === "ami-view") {
        document.getElementById("chat-input").focus();
    }
}

function closePanels() {
    stopSpeaking();
    document.querySelectorAll(".panel-backdrop").forEach(function (panel) {
        panel.hidden = true;
    });
    document.body.classList.remove("panel-open");
}

// Anything with data-open="some-id" opens that panel when clicked
document.querySelectorAll("[data-open]").forEach(function (button) {
    button.addEventListener("click", function () {
        openPanel(button.dataset.open);
    });
});

// The ✕ buttons close the panel
document.querySelectorAll("[data-close]").forEach(function (button) {
    button.addEventListener("click", closePanels);
});

// Clicking the dark area outside a panel closes it
document.querySelectorAll(".panel-backdrop").forEach(function (backdrop) {
    backdrop.addEventListener("click", function (event) {
        if (event.target === backdrop) closePanels();
    });
});

// The Escape key closes it too (or just the calendar, if that's open)
document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    if (calendarIsOpen()) closeCalendar();
    else closePanels();
});


/* ---------- 2. CHATTING WITH AMI ---------- */

const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatSend = document.getElementById("chat-send");
const chatMessages = document.getElementById("chat-messages");

// "120 / 500 · 48 questions left today" under the message box,
// warning as the question gets close to the character limit
const chatCount = document.getElementById("chat-count");
let questionsLeftToday = null;          // from the server; null until we know

function updateChatCount() {
    const limit = chatInput.maxLength;
    const used = chatInput.value.length;
    const left = limit - used;

    let text = used >= limit
        ? used + " / " + limit + " · limit reached"
        : used + " / " + limit;
    if (typeof questionsLeftToday === "number") {
        text += " · " + questionsLeftToday + (questionsLeftToday === 1 ? " question" : " questions") + " left today";
    }
    chatCount.textContent = text;
    chatCount.classList.toggle("near-limit", left <= limit * 0.1 && left > 0);
    chatCount.classList.toggle("at-limit", left <= 0);
}

chatInput.addEventListener("input", updateChatCount);
updateChatCount();

// The whole conversation, in the format Claude expects:
// [{ role: "user", content: "..." }, { role: "assistant", content: "..." }]
const conversation = [];

function addBubble(text, who) {
    const bubble = document.createElement("div");
    bubble.className = "chat-bubble " + who;
    bubble.textContent = text;          // textContent keeps the page safe from injected HTML
    chatMessages.appendChild(bubble);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return bubble;
}

chatForm.addEventListener("submit", async function (event) {
    event.preventDefault();             // stops the browser from loading a new page

    const text = chatInput.value.trim();
    if (!text) return;

    stopSpeaking();                     // a new question interrupts her
    addBubble(text, "user");
    conversation.push({ role: "user", content: text });

    chatInput.value = "";
    updateChatCount();
    chatSend.disabled = true;
    const thinking = addBubble("Ami is thinking…", "ami thinking");

    try {
        const response = await apiFetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                messages: conversation,
                // tell the backend which racecard is open, so Ami can see it
                track: currentCard ? currentCard.track : null,
                date: currentCard ? currentCard.date : null,
                race: currentCard ? currentCard.races[currentRace].number : null
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Something went wrong.");
        }

        thinking.remove();
        const bubble = addBubble(data.response, "ami");
        conversation.push({ role: "assistant", content: data.response });

        addListenButton(bubble, data.response);
        if (voiceOn) speak(data.response, bubble);

        if (typeof data.questions_left_today === "number") {
            questionsLeftToday = data.questions_left_today;
            updateChatCount();
        }

    } catch (error) {
        thinking.remove();
        addBubble(error.message, "ami error");
        conversation.pop();             // forget the failed message so it can be retried
    }

    chatSend.disabled = false;
    chatInput.focus();
});


/* ---------- 2b. AMI'S VOICE ----------
 * Uses the browser's built-in speech (Web Speech API): free, no API key,
 * nothing leaves the computer. Voices differ between browsers and systems.
 */

const canSpeak = "speechSynthesis" in window;
const voiceButton = document.getElementById("ami-voice");
const voiceSetting = document.getElementById("voice-setting");     // switch in Settings
let VOICE_KEY = "racingDeskAmiVoice";   // replaced with a per-user key once we know who's signed in
let voiceOn = false;                    // off until the user turns it on in Settings

let amiVoice = null;

// Pick a warm English voice if the system has one, otherwise any English voice
function chooseVoice() {
    const voices = speechSynthesis.getVoices();
    const favourites = ["Sonia", "Libby", "Aria", "Jenny", "Samantha", "Serena", "Karen",
                        "Google UK English Female", "Zira", "Hazel", "Susan"];
    amiVoice =
        voices.find(function (v) {
            return favourites.some(function (name) { return v.name.includes(name); });
        }) ||
        voices.find(function (v) { return v.lang.startsWith("en-GB"); }) ||
        voices.find(function (v) { return v.lang.startsWith("en"); }) ||
        null;
}

// Turn chat text into something that sounds right out loud
function textForSpeech(text) {
    return text
        .replace(/```[\s\S]*?```/g, " ")                 // skip code blocks
        .replace(/^#+\s*/gm, "")                         // markdown headings
        .replace(/[*_>`|]+/g, " ")                       // other markdown symbols
        // odds: 5-2 -> "5 to 2" (but leave form strings like 2-1-4 alone)
        .replace(/(^|[^\d\-\/])(\d+)\s*[-\/]\s*(\d+)(?![\d\-\/])/g, "$1$2 to $3")
        .replace(/#(\d+)/g, "number $1")                 // #4 -> "number 4"
        .replace(/#/g, " ")                              // any other stray #
        .replace(/\s+/g, " ")
        .trim();
}

function stopSpeaking() {
    if (!canSpeak) return;
    speechSynthesis.cancel();
    document.querySelectorAll(".chat-bubble.speaking").forEach(function (b) {
        b.classList.remove("speaking");
    });
}

function speak(text, bubble) {
    if (!canSpeak) return;
    stopSpeaking();

    const utterance = new SpeechSynthesisUtterance(textForSpeech(text));
    if (amiVoice) utterance.voice = amiVoice;
    utterance.rate = 1.02;
    utterance.pitch = 1.05;

    if (bubble) {
        utterance.onstart = function () { bubble.classList.add("speaking"); };
        utterance.onend = utterance.onerror = function () { bubble.classList.remove("speaking"); };
    }
    speechSynthesis.speak(utterance);
}

// Small "Listen" link under a reply, to hear it again
function addListenButton(bubble, text) {
    if (!canSpeak) return;
    const button = makeElement("button", "listen-button", "▶ LISTEN");
    button.type = "button";
    button.addEventListener("click", function () { speak(text, bubble); });
    bubble.append(button);
}

// One setting, two controls: the switch in Settings and the button in Ami's header
function setVoice(on, save) {
    voiceOn = on;
    if (!voiceOn) stopSpeaking();
    if (save) {
        try { localStorage.setItem(VOICE_KEY, voiceOn ? "on" : "off"); } catch (e) { /* not saved */ }
    }
    voiceSetting.checked = voiceOn;
    voiceButton.textContent = voiceOn ? "🔊 VOICE ON" : "🔇 VOICE OFF";
    voiceButton.setAttribute("aria-pressed", String(voiceOn));
}

// Called by loadUser() once we know whose desk this is
function loadVoiceSetting(username) {
    VOICE_KEY = "racingDeskAmiVoice:" + username;
    let saved = null;
    try { saved = localStorage.getItem(VOICE_KEY); } catch (e) { /* storage blocked */ }
    setVoice(canSpeak && saved === "on", false);
}

if (canSpeak) {
    chooseVoice();
    speechSynthesis.addEventListener("voiceschanged", chooseVoice);   // voices load late in Chrome

    voiceButton.hidden = false;
    setVoice(false, false);

    voiceSetting.addEventListener("change", function () { setVoice(voiceSetting.checked, true); });
    voiceButton.addEventListener("click", function () { setVoice(!voiceOn, true); });

    document.getElementById("voice-test").addEventListener("click", function () {
        speak("Good day! This is how I'll sound when I read my replies to you.");
    });

    // Let the greeting be heard too
    const greeting = chatMessages.querySelector(".chat-bubble.ami");
    if (greeting) addListenButton(greeting, greeting.textContent);
} else {
    // This browser can't speak: show the setting, but greyed out with a reason
    voiceSetting.disabled = true;
    document.getElementById("voice-test").hidden = true;
    document.getElementById("voice-setting-help").textContent =
        "Your browser doesn't support speech, so Ami can't read replies aloud here.";
}


/* ---------- 3. RACECARD DATA FROM THE BACKEND ----------
 * The Flask backend (/api/racecard) decides where the data comes from:
 * a real provider once one is connected, or demo data until then.
 * These pages just show whatever it sends back.
 */

let currentCard = null;      // the whole card for the selected track
let currentRace = 0;         // which race (index) the Horses and Odds panels show

// Small helper so we never put raw text into the page as HTML
function makeElement(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
}

// Turn US odds like "5-2" (or "5/2", or a results-chart number like "3.40")
// into numbers. Returns null if invalid.
function parseOdds(text) {
    if (!text) return null;
    const match = String(text).trim().match(/^(\d+(?:\.\d+)?)(?:\s*[-\/]\s*(\d+(?:\.\d+)?))?$/);
    if (!match) return null;
    const num = parseFloat(match[1]);
    const den = match[2] ? parseFloat(match[2]) : 1;     // "3.40" means 3.40-1
    if (den === 0) return null;
    return {
        decimal: num / den + 1,                 // total return per 1 bet
        chance: den / (num + den) * 100,        // implied % chance
        pays: 2 * (num / den + 1)               // what a $2 win bet returns
    };
}

// Final/live odds if we have them, otherwise the morning line
function bestOdds(horse) {
    return horse.live_odds || horse.morning_line;
}

// 1 -> "1st", 2 -> "2nd", 3 -> "3rd", 4 -> "4th" ...
function ordinal(n) {
    const s = ["th", "st", "nd", "rd"];
    const v = n % 100;
    return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

function isHistorical() {
    return currentCard && currentCard.source === "historical";
}

function activeRunners(race) {
    return race.runners.filter(function (h) { return !h.scratched; });
}

function hasResults(race) {
    return race.runners.some(function (h) { return h.finish; });
}

// Open Ami with a question already typed in
function askAmiAbout(question) {
    openPanel("ami-view");
    chatInput.value = question.slice(0, chatInput.maxLength);
    updateChatCount();
    chatInput.focus();
}

// Every panel has its own racecourse dropdown (class="track-select").
// They all show the same list and always point at the same track.
function trackSelects() {
    return document.querySelectorAll(".track-select");
}

async function loadTracks() {
    let tracks = [];
    try {
        const url = "/api/tracks" + (currentDate ? "?date=" + encodeURIComponent(currentDate) : "");
        const response = await apiFetch(url);
        const data = await response.json();
        tracks = data.tracks;
    } catch (error) {
        /* handled below: each dropdown says so */
    }

    trackSelects().forEach(function (select) {
        select.innerHTML = "";
        if (tracks.length === 0) {
            select.append(makeElement("option", "", "Couldn't load racecourses"));
            return;
        }
        tracks.forEach(function (track) {
            const option = makeElement("option", "", track.name);
            option.value = track.id;
            select.append(option);
        });
    });
    return tracks;
}

async function loadRacecard(track) {
    try {
        const response = await apiFetch("/api/racecard?track=" + encodeURIComponent(track) +
                                        (currentDate ? "&date=" + encodeURIComponent(currentDate) : ""));
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Couldn't load the racecard.");

        currentCard = data;
        currentRace = 0;
        trackSelects().forEach(function (select) { select.value = track; });
    } catch (error) {
        currentCard = null;
        document.querySelectorAll(".source-notice").forEach(function (el) {
            el.textContent = error.message.toUpperCase();
        });
        return;
    }
    renderAll();
}

function renderAll() {
    renderSourceNotice();
    renderRaces();
    renderRaceTabs();
    renderHorses();
    renderOdds();
}

// Tell the user honestly whether this is real or demo data
function renderSourceNotice() {
    const day = currentCard.date ? " · " + formatDay(currentCard.date) : "";
    const text = (currentCard.name + day + " — " + (currentCard.source_label || "")).toUpperCase();
    document.querySelectorAll(".source-notice").forEach(function (el) {
        el.textContent = text;
        el.classList.toggle("live", currentCard.source !== "demo");   // green for real data
    });
}

// Changing the track in any panel changes it everywhere
trackSelects().forEach(function (select) {
    select.addEventListener("change", function (event) {
        loadRacecard(event.target.value);
    });
});


/* ---------- 3b. RACE DAY CALENDAR ----------
 * The backend lists the days we have data for (one file each in data/races/).
 * Every .date-button opens the same little calendar; only race days can be picked.
 * With no day files (just the demo races.json) the date buttons stay hidden.
 */

let raceDays = [];           // ["2026-05-01", "2026-05-02", ...]
let lockedDays = 0;          // race days the user's plan doesn't include
let currentDate = null;      // the day being shown, or null for undated demo data
let calendarMonth = null;    // first day of the month the calendar shows

const calendar = document.getElementById("calendar");

// "2026-05-02" -> a Date at local midnight (new Date("2026-05-02") would be UTC)
function parseDay(day) {
    const parts = day.split("-").map(Number);
    return new Date(parts[0], parts[1] - 1, parts[2]);
}

function dayKey(date) {
    return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0") + "-" +
           String(date.getDate()).padStart(2, "0");
}

// "2026-05-02" -> "Sat, May 2, 2026"
function formatDay(day) {
    return parseDay(day).toLocaleDateString("en-US",
        { weekday: "short", month: "short", day: "numeric", year: "numeric" });
}

async function loadDays() {
    try {
        const response = await apiFetch("/api/days");
        const data = await response.json();
        raceDays = data.days;
        currentDate = data.latest;
        lockedDays = data.locked_days || 0;
    } catch (error) {
        raceDays = [];
        currentDate = null;
        lockedDays = 0;
    }

    // On plans without every race day, the calendar says how to see the rest
    document.getElementById("calendar-upgrade").hidden = lockedDays === 0;
    document.getElementById("calendar-upgrade-text").textContent =
        "Your plan shows the latest race day. Pro and Premium unlock " + lockedDays +
        (lockedDays === 1 ? " more day." : " more days.");

    const hasDays = raceDays.length > 0;
    document.querySelectorAll(".date-button").forEach(function (b) { b.hidden = !hasDays; });
    document.getElementById("desk-date").hidden = hasDays;
    showCurrentDate();
}

function showCurrentDate() {
    document.querySelectorAll(".date-label").forEach(function (el) {
        el.textContent = currentDate ? formatDay(currentDate) : "";
    });
}

// Pick a day: reload that day's racecourses, keeping the same track if it raced that day
async function selectDay(day) {
    closeCalendar();
    if (day === currentDate) return;

    const previousTrack = currentCard ? currentCard.track : null;
    currentDate = day;
    showCurrentDate();

    const tracks = await loadTracks();
    if (tracks.length === 0) return;
    const keep = tracks.some(function (t) { return t.id === previousTrack; });
    loadRacecard(keep ? previousTrack : tracks[0].id);
}

function calendarIsOpen() {
    return !calendar.hidden;
}

function closeCalendar() {
    if (!calendarIsOpen()) return;
    calendar.hidden = true;
    if (calendar.opener) calendar.opener.focus();
}

function openCalendar(button) {
    const day = parseDay(currentDate || raceDays[raceDays.length - 1]);
    calendarMonth = new Date(day.getFullYear(), day.getMonth(), 1);
    calendar.opener = button;
    calendar.hidden = false;
    renderCalendar();

    // Sit just under the button, kept inside the window
    const rect = button.getBoundingClientRect();
    const width = calendar.offsetWidth;
    const left = Math.min(Math.max(8, rect.left), window.innerWidth - width - 8);
    const height = calendar.offsetHeight;
    let top = rect.bottom + 6;                                  // below the button if it fits
    if (top + height > window.innerHeight - 8) {
        const above = rect.top - height - 6;
        top = above >= 8 ? above                                // else above it
                         : Math.max(8, window.innerHeight - height - 8);   // else as low as fits
    }
    calendar.style.left = left + "px";
    calendar.style.top = top + "px";

    const focusTarget = calendar.querySelector(".calendar-day.selected") ||
                        calendar.querySelector(".calendar-day.has-races");
    if (focusTarget) focusTarget.focus();
}

function renderCalendar() {
    const grid = document.getElementById("calendar-grid");
    grid.innerHTML = "";

    document.getElementById("calendar-month").textContent =
        calendarMonth.toLocaleDateString("en-US", { month: "long", year: "numeric" });

    // Only allow paging between the first and last months that have race days
    const first = parseDay(raceDays[0]);
    const last = parseDay(raceDays[raceDays.length - 1]);
    const monthIndex = function (d) { return d.getFullYear() * 12 + d.getMonth(); };
    document.getElementById("calendar-prev").disabled = monthIndex(calendarMonth) <= monthIndex(first);
    document.getElementById("calendar-next").disabled = monthIndex(calendarMonth) >= monthIndex(last);

    ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"].forEach(function (name) {
        grid.append(makeElement("span", "calendar-weekday", name));
    });

    // Blank cells before the 1st, so it lands on the right weekday
    for (let i = 0; i < calendarMonth.getDay(); i++) {
        grid.append(makeElement("span", "calendar-blank"));
    }

    const daysInMonth = new Date(calendarMonth.getFullYear(), calendarMonth.getMonth() + 1, 0).getDate();
    for (let d = 1; d <= daysInMonth; d++) {
        const key = dayKey(new Date(calendarMonth.getFullYear(), calendarMonth.getMonth(), d));
        const hasRaces = raceDays.includes(key);

        const cell = makeElement("button", "calendar-day" +
            (hasRaces ? " has-races" : "") + (key === currentDate ? " selected" : ""), d);
        cell.type = "button";
        cell.disabled = !hasRaces;
        cell.setAttribute("aria-label", formatDay(key) + (hasRaces ? "" : ", no race data"));
        if (key === currentDate) cell.setAttribute("aria-current", "date");
        if (hasRaces) {
            cell.addEventListener("click", function () { selectDay(key); });
        }
        grid.append(cell);
    }
}

function moveCalendarMonth(step) {
    calendarMonth = new Date(calendarMonth.getFullYear(), calendarMonth.getMonth() + step, 1);
    renderCalendar();
}

document.getElementById("calendar-prev").addEventListener("click", function () { moveCalendarMonth(-1); });
document.getElementById("calendar-next").addEventListener("click", function () { moveCalendarMonth(1); });

document.querySelectorAll(".date-button").forEach(function (button) {
    button.addEventListener("click", function (event) {
        event.stopPropagation();
        if (calendarIsOpen() && calendar.opener === button) closeCalendar();
        else openCalendar(button);
    });
});

// Clicking anywhere else closes the calendar (without closing the panel underneath)
document.addEventListener("click", function (event) {
    if (!calendarIsOpen()) return;
    if (calendar.contains(event.target) || event.target.closest(".date-button")) return;
    closeCalendar();
    // A click on the dark backdrop only closes the calendar, not the panel too
    if (event.target.classList.contains("panel-backdrop")) event.stopPropagation();
}, true);

// Don't leave it floating away from its button
window.addEventListener("resize", closeCalendar);
document.addEventListener("scroll", function (event) {
    if (calendarIsOpen() && !calendar.contains(event.target)) closeCalendar();
}, true);       // true: also catches scrolling inside a panel


/* ---------- 4. TODAY'S RACES ---------- */

function renderRaces() {
    const list = document.getElementById("race-list");
    list.innerHTML = "";

    currentCard.races.forEach(function (race, index) {
        const card = makeElement("article", "race-card");

        const header = makeElement("div", "race-card-header");
        header.append(makeElement("span", "", "RACE " + race.number),
                      makeElement("span", "", "POST " + race.post_time));
        card.append(header);

        card.append(makeElement("h3", "", race.name));

        const details = makeElement("div", "race-details");
        [race.distance, race.surface, race.class, "Purse " + race.purse, activeRunners(race).length + " runners"]
            .forEach(function (d) { details.append(makeElement("span", "", d)); });
        card.append(details);

        // If the race has been run, show the winner
        const winner = race.runners.find(function (h) { return h.finish === 1; });
        if (winner) {
            card.append(makeElement("p", "race-result",
                "Winner: #" + winner.program + " " + winner.name +
                (winner.live_odds ? " at " + winner.live_odds : "")));
        }

        const buttons = makeElement("div", "race-buttons");
        const runners = makeElement("button", "race-button", "VIEW RUNNERS →");
        runners.type = "button";
        runners.addEventListener("click", function () {
            currentRace = index;
            renderRaceTabs(); renderHorses(); renderOdds();
            openPanel("horses-view");
        });
        const odds = makeElement("button", "race-button secondary", "VIEW ODDS →");
        odds.type = "button";
        odds.addEventListener("click", function () {
            currentRace = index;
            renderRaceTabs(); renderHorses(); renderOdds();
            openPanel("odds-view");
        });
        buttons.append(runners, odds);
        card.append(buttons);

        list.append(card);
    });
}

// "Race 1 | Race 2" buttons at the top of the Horses and Odds panels
function renderRaceTabs() {
    document.querySelectorAll(".race-tabs").forEach(function (container) {
        container.innerHTML = "";
        currentCard.races.forEach(function (race, index) {
            const tab = makeElement("button", "race-tab" + (index === currentRace ? " active" : ""),
                                    "Race " + race.number);
            tab.type = "button";
            tab.addEventListener("click", function () {
                currentRace = index;
                renderRaceTabs(); renderHorses(); renderOdds();
            });
            container.append(tab);
        });
    });
}


/* ---------- 5. HORSE PROFILES ---------- */

// "Kentucky · foaled Mar 28, 2024", "USA · foaled 2022", or null when we know neither
function bredText(horse) {
    let foaled = horse.foaled ? String(horse.foaled) : "";
    if (/^\d{4}-\d{2}-\d{2}$/.test(foaled)) {
        foaled = new Date(foaled + "T00:00:00Z").toLocaleDateString("en-US",
            { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
    }
    const parts = [horse.bred, foaled ? "foaled " + foaled : ""].filter(Boolean);
    return parts.length ? parts.join(" · ") : null;
}

function renderHorses() {
    const race = currentCard.races[currentRace];
    const list = document.getElementById("horse-list");
    list.innerHTML = "";

    document.getElementById("horses-subtitle").textContent =
        currentCard.name + ", Race " + race.number + " — " + race.name + ". Pedigree, form and connections.";

    race.runners.forEach(function (horse) {
        const card = makeElement("article", "horse-card" + (horse.scratched ? " scratched" : ""));

        const ageSex = [horse.age ? horse.age + "YO" : "", (horse.sex || "").toUpperCase()].join(" ").trim();
        const status = horse.scratched ? "SCRATCHED"
                     : horse.finish ? "FINISHED " + ordinal(horse.finish).toUpperCase()
                     : "FORM: " + (horse.form || "—");

        const header = makeElement("div", "race-card-header");
        header.append(makeElement("span", "", "#" + horse.program + (ageSex ? " · " + ageSex : "")),
                      makeElement("span", horse.finish === 1 ? "winner-text" : "", status));
        card.append(header);

        card.append(makeElement("h3", "", horse.name));

        const facts = makeElement("dl", "horse-facts");
        [
            ["Colour", horse.colour],
            ["Sire", horse.sire],
            ["Dam", horse.dam],
            ["Dam's sire", horse.damsire],
            ["Bred", bredText(horse)],
            ["Breeder", horse.breeder],
            ["Trainer", horse.trainer],
            ["Jockey", horse.jockey],
            ["Morning line", horse.morning_line],
            [isHistorical() ? "Final odds" : "Live odds", horse.live_odds]
        ].forEach(function (pair) {
            if (!pair[1]) return;                       // skip anything we don't have
            facts.append(makeElement("dt", "", pair[0]), makeElement("dd", "", pair[1]));
        });
        card.append(facts);

        if (horse.note) card.append(makeElement("p", "race-description", horse.note));

        const ask = makeElement("button", "race-button", "ASK AMI ABOUT " + horse.name.toUpperCase() + " →");
        ask.type = "button";
        ask.addEventListener("click", function () {
            // Ami can see the whole racecard, so the question can stay short
            askAmiAbout(horse.finish
                ? "How did " + horse.name + " run in Race " + race.number + ", compared with what the odds suggested?"
                : "Can you help me assess " + horse.name + " in Race " + race.number + "?");
        });
        card.append(ask);

        list.append(card);
    });
}


/* ---------- 6. ODDS & FAVOURITES ---------- */

function renderOdds() {
    const race = currentCard.races[currentRace];
    const body = document.getElementById("odds-body");
    const results = hasResults(race);
    body.innerHTML = "";

    document.getElementById("odds-subtitle").textContent =
        currentCard.name + ", Race " + race.number + " — " + race.name + " (post " + race.post_time + ").";
    document.getElementById("live-odds-header").textContent = isHistorical() ? "Final odds" : "Live odds";
    document.getElementById("odds-table").classList.toggle("show-finish", results);

    // Shortest odds first = the favourite at the top; scratched horses at the bottom
    const sorted = race.runners.slice().sort(function (a, b) {
        if (a.scratched !== b.scratched) return a.scratched ? 1 : -1;
        // A horse with no odds at all (no morning line or final odds) sorts last
        const oa = parseOdds(bestOdds(a)), ob = parseOdds(bestOdds(b));
        return (oa ? oa.decimal : Infinity) - (ob ? ob.decimal : Infinity);
    });

    let totalChance = 0;

    sorted.forEach(function (horse, index) {
        const row = document.createElement("tr");
        const nameCell = makeElement("td", "", horse.name);

        if (horse.scratched) {
            row.className = "scratched-row";
            nameCell.append(makeElement("span", "scr-tag", "SCR"));
            row.append(
                makeElement("td", "program-cell", horse.program), nameCell,
                makeElement("td", horse.morning_line ? "" : "muted", horse.morning_line || "—"),
                makeElement("td", "muted", "—"), makeElement("td", "muted", "—"),
                makeElement("td", "muted", "—"), makeElement("td", "finish-col muted", "—")
            );
            body.append(row);
            return;
        }

        const o = parseOdds(bestOdds(horse));
        if (o) totalChance += o.chance;

        if (index === 0 && o) nameCell.append(makeElement("span", "fav-tag", "FAV"));
        if (horse.finish === 1) row.className = "winner-row";

        row.append(
            makeElement("td", "program-cell", horse.program),
            nameCell,
            makeElement("td", horse.morning_line ? "" : "muted", horse.morning_line || "—"),
            makeElement("td", horse.live_odds ? "" : "muted", horse.live_odds || "—"),
            makeElement("td", o ? "" : "muted", o ? o.chance.toFixed(1) + "%" : "—"),
            makeElement("td", o ? "" : "muted", o ? "$" + o.pays.toFixed(2) : "—"),
            makeElement("td", "finish-col" + (horse.finish === 1 ? " winner-text" : ""),
                        horse.finish ? ordinal(horse.finish) : "—")
        );
        body.append(row);
    });

    const hasLive = race.runners.some(function (h) { return h.live_odds; });
    let intro;
    if (isHistorical() && hasLive) {
        intro = "Final odds are the tote odds when betting closed; \"$2 win pays\" is roughly what a winning $2 bet returned. ";
    } else if (hasLive) {
        intro = "Live odds update until post time. ";
    } else {
        intro = "No live odds — figures use the morning line, the track handicapper's estimate before betting opens. ";
    }

    document.getElementById("odds-footnote").textContent = intro +
        "US racing is pari-mutuel: odds depend on how much is bet on each horse. " +
        "The implied chances add up to " + totalChance.toFixed(1) + "%" +
        (totalChance > 100 ? " — the amount over 100% reflects the track's takeout." : ".") +
        (results ? " The favourite doesn't always win: compare the Finish column with the odds." : "");
}

document.getElementById("odds-input").addEventListener("input", function (event) {
    const result = document.getElementById("odds-result");
    const value = event.target.value;
    if (!value.trim()) { result.textContent = "—"; return; }

    const o = parseOdds(value);
    result.textContent = o
        ? "Implied chance " + o.chance.toFixed(1) + "% · a $2 win bet pays $" + o.pays.toFixed(2) +
          " · decimal " + o.decimal.toFixed(2)
        : "Use odds like 5-2, or a chart number like 3.40";
});


/* ---------- 7. MY NOTEBOOK ----------
 * Saved in the browser's localStorage for now. Later (Sprint 4) these can
 * move into the SQLite database so they follow the user between devices.
 */

let NOTES_KEY = "racingDeskNotes";      // replaced with a per-user key once we know who's signed in

function loadNotes() {
    try {
        return JSON.parse(localStorage.getItem(NOTES_KEY)) || [];
    } catch (e) {
        return [];
    }
}

function saveNotes(notes) {
    try {
        localStorage.setItem(NOTES_KEY, JSON.stringify(notes));
    } catch (e) {
        /* storage unavailable — notes just won't persist */
    }
}

function renderNotes() {
    const list = document.getElementById("note-list");
    const notes = loadNotes();
    list.innerHTML = "";

    if (notes.length === 0) {
        list.append(makeElement("p", "note-empty", "No notes yet. Your first observation goes above."));
        return;
    }

    notes.forEach(function (note) {
        const card = makeElement("article", "note-card");
        card.append(makeElement("span", "note-date", note.date));
        card.append(makeElement("p", "", note.text));

        const del = makeElement("button", "note-delete", "Delete");
        del.type = "button";
        del.addEventListener("click", function () {
            saveNotes(loadNotes().filter(function (n) { return n.id !== note.id; }));
            renderNotes();
        });
        card.append(del);

        list.append(card);
    });
}

document.getElementById("note-form").addEventListener("submit", function (event) {
    event.preventDefault();
    const input = document.getElementById("note-input");
    const text = input.value.trim();
    if (!text) return;

    const notes = loadNotes();
    notes.unshift({                      // newest note first
        id: Date.now(),
        date: new Date().toLocaleString(),
        text: text
    });
    saveNotes(notes);

    input.value = "";
    renderNotes();
});


/* ---------- 8. FILL EVERYTHING IN WHEN THE PAGE LOADS ---------- */

async function start() {
    await loadUser();
    renderNotes();
    await loadDays();
    const tracks = await loadTracks();
    if (tracks.length > 0) loadRacecard(tracks[0].id);
}

start();
