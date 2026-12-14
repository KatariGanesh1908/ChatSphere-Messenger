
// ===============================
// SIGN UP FORM
// ===============================

const signupForm = document.getElementById("signupForm");
const otpForm = document.getElementById("otpForm");

if (signupForm) {
    signupForm.addEventListener("submit", async function (event) {
        event.preventDefault();

        const userData = {
            full_name: document.getElementById("full_name").value,
            email: document.getElementById("email").value,
            phone: document.getElementById("phone").value,
            password: document.getElementById("password").value
        };

        const message = document.getElementById("message");

        try {
            const response = await fetch("/signup", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(userData)
            });

            const result = await response.json();

            message.textContent = result.message || result.detail;

            if (response.ok) {

                document.getElementById("otpEmail").value =
                    userData.email;

                signupForm.style.display = "none";
                otpForm.style.display = "block";

                message.textContent =
                    "OTP sent! Please check your email.";

            }

        } catch (error) {
            message.textContent =
                "Something went wrong. Please try again.";
        }
    });
}


// ===============================
// OTP VERIFICATION FORM
// ===============================

if (otpForm) {
    otpForm.addEventListener("submit", async function (event) {
        event.preventDefault();

        const email = document.getElementById("otpEmail").value;
        const otp = document.getElementById("otp").value;

        const message = document.getElementById("message");

        try {
            const response = await fetch("/verify-otp", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    email: email,
                    otp: otp
                })
            });

            const result = await response.json();

            message.textContent =
                result.message || result.detail;

            if (response.ok) {

                message.style.color = "green";

                otpForm.style.display = "none";

                setTimeout(function () {
                    window.location.href = "/signin";
                }, 2000);

            } else {
                message.style.color = "red";
            }

        } catch (error) {
            message.textContent =
                "Something went wrong. Please try again.";

            message.style.color = "red";
        }
    });
}



// ===============================
// SIGN IN FORM
// ===============================

const signinForm = document.getElementById("signinForm");

if (signinForm) {
    signinForm.addEventListener("submit", async function (event) {
        event.preventDefault();

        const loginData = {
            email: document.getElementById("email").value,
            password: document.getElementById("password").value
        };

        try {
            const response = await fetch("/signin", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(loginData)
            });

            const result = await response.json();

            document.getElementById("message").textContent =
                result.message || result.detail;

            if (response.ok) {
                window.location.href = "/dashboard";
            }

        } catch (error) {
            document.getElementById("message").textContent =
                "Something went wrong. Please try again.";
        }
    });
}


// ===============================
// DISPLAY USER NAME
// ===============================

const userName = document.getElementById("userName");

if (userName) {
    userName.textContent =
        localStorage.getItem("userName") || "User";
}


// ===============================
// LOGOUT
// ===============================

async function logout() {
    try {
        const response = await fetch("/logout", {
            method: "POST"
        });

        if (response.ok) {
            localStorage.removeItem("userName");
            window.location.href = "/";
        }
    } catch (error) {
        alert("Logout failed. Please try again.");
    }
}


// SEND MESSAGE
// ===============================
// SEND CHAT MESSAGE
// ===============================

const messageForm = document.getElementById("messageForm");

if (messageForm) {
    messageForm.addEventListener("submit", async function(event) {
        event.preventDefault();

        const receiverId = document.getElementById("receiverId").value;
        const messageInput = document.getElementById("messageText");
        const messageText = messageInput.value.trim();
        const status = document.getElementById("messageStatus");

        if (!receiverId) {
            status.textContent = "Please select a contact first.";
            status.style.color = "red";
            return;
        }

        if (!messageText) {
            status.textContent = "Please type a message.";
            status.style.color = "red";
            return;
        }

        try {
            const response = await fetch("/send-message", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    receiver_id: parseInt(receiverId),
                    message_text: messageText
                })
            });

            const result = await response.json();

            if (response.ok) {
                messageInput.value = "";
                status.textContent = "";

                if (typeof loadMessages === "function") {
                    await loadMessages();
                }
            } else {
                status.textContent =
                    result.detail || "Failed to send message";
                status.style.color = "red";
            }

        } catch (error) {
            status.textContent = "Something went wrong!";
            status.style.color = "red";
        }
    });
}