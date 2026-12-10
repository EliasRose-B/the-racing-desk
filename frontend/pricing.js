/* THE RACING DESK — Plans & pricing page
 *
 * Shows the plans from /api/plans. Signed-in users can switch plan
 * (DEMO: no payment is taken); everyone else is sent to sign up first.
 */

const grid = document.getElementById("plan-grid");
const message = document.getElementById("plan-message");

let currentPlan = null;      // the signed-in user's plan id, or null if signed out

function makeElement(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
}

function priceText(price) {
    return price === 0 ? "$0" : "$" + price.toFixed(2);
}

function renderPlans(plans) {
    grid.innerHTML = "";

    plans.forEach(function (plan) {
        const isCurrent = plan.id === currentPlan;
        const card = makeElement("article", "paper plan-card" +
            (plan.highlight ? " highlight" : "") + (isCurrent ? " current" : ""));

        const label = isCurrent ? "YOUR PLAN" : plan.highlight ? "MOST POPULAR" : "PLAN";
        card.append(makeElement("span", "paper-label", label));
        card.append(makeElement("h3", "", plan.name));
        card.append(makeElement("p", "plan-tagline", plan.tagline));

        const price = makeElement("p", "plan-price");
        price.append(makeElement("strong", "", priceText(plan.price)));
        price.append(makeElement("span", "", " / month"));
        card.append(price);

        const list = makeElement("ul", "plan-features");
        plan.features.forEach(function (feature) {
            list.append(makeElement("li", "", feature));
        });
        card.append(list);

        card.append(planButton(plan, isCurrent));
        grid.append(card);
    });
}

function planButton(plan, isCurrent) {
    // Signed out: every plan starts with creating an account
    if (currentPlan === null) {
        const link = makeElement("a", "race-button plan-button", "GET STARTED →");
        link.href = "/login";
        return link;
    }

    const button = makeElement("button", "race-button plan-button",
        isCurrent ? "YOUR CURRENT PLAN" : "SWITCH TO " + plan.name.toUpperCase() + " →");
    button.type = "button";
    button.disabled = isCurrent;
    button.addEventListener("click", function () { choosePlan(plan); });
    return button;
}

async function choosePlan(plan) {
    message.textContent = "";
    grid.querySelectorAll("button").forEach(function (b) { b.disabled = true; });

    try {
        const response = await fetch("/api/plan", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ plan: plan.id })
        });
        if (response.status === 401) { window.location.href = "/login"; return; }
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Couldn't change your plan.");

        currentPlan = data.plan.id;
        message.textContent = "You're now on the " + data.plan.name + " plan: " +
            data.limits.questions_per_day + " questions to Ami a day. Head back to your desk to use it.";
        message.classList.remove("error");
    } catch (error) {
        message.textContent = error.message;
        message.classList.add("error");
    }
    loadPlans();
}

async function loadPlans() {
    try {
        const response = await fetch("/api/plans");
        const data = await response.json();
        currentPlan = data.current;

        const back = document.getElementById("pricing-back");
        if (currentPlan !== null) {
            back.textContent = "← BACK TO DESK";
            back.href = "/";
        }
        renderPlans(data.plans);
    } catch (error) {
        grid.innerHTML = "";
        grid.append(makeElement("p", "plan-message error", "Couldn't load the plans. Please refresh the page."));
    }
}

loadPlans();
