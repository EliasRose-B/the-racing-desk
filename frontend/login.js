/* THE RACING DESK — Sign in / create account page */

let mode = "login";      // "login" or "signup"

const form = document.getElementById("login-form");
const errorBox = document.getElementById("login-error");
const submit = document.getElementById("login-submit");
const password = document.getElementById("password");

// Switch between "Sign in" and "Create account"
function setMode(newMode) {
    mode = newMode;
    const signingUp = mode === "signup";

    document.querySelectorAll(".login-tab").forEach(function (tab) {
        tab.classList.toggle("active", tab.dataset.mode === mode);
    });
    document.querySelectorAll(".signup-only").forEach(function (el) {
        el.hidden = !signingUp;
    });

    document.getElementById("login-title").textContent = signingUp ? "Pull up a chair." : "Welcome back.";
    document.getElementById("login-intro").textContent = signingUp
        ? "Create an account to get your own racing desk."
        : "Sign in to open your racing desk.";
    submit.textContent = signingUp ? "CREATE ACCOUNT →" : "SIGN IN →";
    password.autocomplete = signingUp ? "new-password" : "current-password";
    errorBox.textContent = "";
}

document.querySelectorAll(".login-tab").forEach(function (tab) {
    tab.addEventListener("click", function () { setMode(tab.dataset.mode); });
});

form.addEventListener("submit", async function (event) {
    event.preventDefault();             // stay on this page while we check
    errorBox.textContent = "";

    const body = {
        username: document.getElementById("username").value.trim(),
        password: password.value
    };
    if (mode === "signup") {
        body.display_name = document.getElementById("display-name").value.trim();
    }

    if (!body.username || !body.password) {
        errorBox.textContent = "Please fill in your username and password.";
        return;
    }

    submit.disabled = true;

    try {
        const response = await fetch(mode === "signup" ? "/api/signup" : "/api/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body)
        });
        const data = await response.json();

        if (!response.ok) throw new Error(data.error || "Something went wrong.");

        window.location.href = "/";      // signed in: go to the desk
    } catch (error) {
        errorBox.textContent = error.message;
        submit.disabled = false;
    }
});
