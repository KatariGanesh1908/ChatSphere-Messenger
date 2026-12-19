
// Get AI assistant elements
const aiButton = document.getElementById("aiAssistantButton");
const aiWindow = document.getElementById("aiAssistantWindow");
const aiCloseButton = document.getElementById("aiCloseButton");
const aiNewChatButton = document.getElementById("aiNewChat");
const aiInputForm = document.getElementById("aiInputForm");
const aiMessageInput = document.getElementById("aiMessageInput");
const aiMessages = document.getElementById("aiMessages");
const aiSendButton = document.getElementById("aiSendButton");

// Store the current conversation ID
let aiConversationId = null;

// Open AI window
aiButton.addEventListener("click", function () {
    aiWindow.classList.add("open");
    aiMessageInput.focus();
});

// Close AI window
aiCloseButton.addEventListener("click", function () {
    aiWindow.classList.remove("open");
});

// Add a message to the chat window
function addAIMessage(message, sender) {
    const messageElement = document.createElement("div");

    messageElement.className =
        sender === "user"
            ? "ai-message ai-user-message"
            : "ai-message ai-bot-message";

    // Use textContent to display text safely
    messageElement.textContent = message;

    aiMessages.appendChild(messageElement);
    aiMessages.scrollTop = aiMessages.scrollHeight;

    return messageElement;
}

// Start a new AI conversation
aiNewChatButton.addEventListener("click", function () {
    aiConversationId = null;

    aiMessages.innerHTML = "";

    addAIMessage(
        "New conversation started! What would you like to ask?",
        "assistant"
    );

    aiMessageInput.focus();
});

// Send message to backend
aiInputForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    const message = aiMessageInput.value.trim();

    if (!message) {
        return;
    }

    // Display user's message
    addAIMessage(message, "user");

    aiMessageInput.value = "";
    aiSendButton.disabled = true;
    aiMessageInput.disabled = true;

    const loadingMessage = addAIMessage(
        "AI is thinking...",
        "assistant"
    );

    try {
        const requestData = {
            message: message
        };

        // Reuse conversation ID for follow-up questions
        if (aiConversationId !== null) {
            requestData.conversation_id = aiConversationId;
        }

        const response = await fetch("/api/ai/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            credentials: "same-origin",
            body: JSON.stringify(requestData)
        });

        const data = await response.json();

        loadingMessage.remove();

        if (!response.ok) {
            throw new Error(
                data.detail || "Unable to get an AI response."
            );
        }

        // Save conversation ID returned by backend
        aiConversationId = data.conversation_id;

        // Display AI answer
        addAIMessage(data.answer, "assistant");

    } catch (error) {
        loadingMessage.remove();

        addAIMessage(
            "Sorry, something went wrong: " + error.message,
            "assistant"
        );

        console.error("AI Assistant Error:", error);

    } finally {
        aiSendButton.disabled = false;
        aiMessageInput.disabled = false;
        aiMessageInput.focus();
    }
});
