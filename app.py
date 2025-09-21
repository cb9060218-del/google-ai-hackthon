# app.py
import google.generativeai as genai
from flask import Flask, render_template, request, jsonify, send_file
from flask_cors import CORS
import io
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import traceback
import textwrap

app = Flask(__name__)
CORS(app)

# --- Configure Gemini (replace API key) ---
genai.configure(api_key="YOUR_API_KEY")

# --- Globals & initial system prompt ---
system_role = "You are an AI Interview Coach. Be helpful, professional, and challenging."
difficulty = "medium"

model = genai.GenerativeModel("gemini-pro")
chat = model.start_chat(history=[{"role": "system", "parts": [system_role]}])

# Local history (reliable): list of { role: 'system'|'user'|'ai', message: '...' }
local_history = [{"role": "system", "message": system_role}]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat_with_ai():
    """
    Request JSON:
      { "message": "<text>", "mode": "normal"|"quiz"|"feedback" }
    """
    global chat, local_history, difficulty
    try:
        data = request.get_json(force=True) or {}
        user_message = (data.get("message") or "").strip()
        mode = (data.get("mode") or "normal").lower()

        # Validate / route behaviours:
        if mode == "normal":
            if not user_message:
                return jsonify({"response": "⚠️ Please type a message."}), 400
            local_history.append({"role": "user", "message": user_message})
            resp = chat.send_message(user_message)

        elif mode == "quiz":
            # AI should ask a single interview question of configured difficulty
            prompt = f"Ask one {difficulty} level interview question for practice. Keep it concise and label it 'Question:'."
            resp = chat.send_message(prompt)

        elif mode == "feedback":
            if not user_message:
                return jsonify({"response": "⚠️ Provide the answer to be reviewed (feedback mode)."}), 400
            local_history.append({"role": "user", "message": user_message})
            prompt = (
                "You are an experienced interviewer and coach. Rate the following interview answer on a scale of 1-10, "
                "give a short explanation, provide 3 concise improvement tips, and a one-sentence model answer.\n\n"
                f"Answer: {user_message}"
            )
            resp = chat.send_message(prompt)

        else:
            # unknown mode -> treat as normal
            if not user_message:
                return jsonify({"response": "⚠️ Please type a message."}), 400
            local_history.append({"role": "user", "message": user_message})
            resp = chat.send_message(user_message)

        # Get text safely
        response_text = getattr(resp, "text", None)
        if not response_text:
            # fallback to string representation
            response_text = str(resp)

        # Store AI response in local history
        local_history.append({"role": "ai", "message": response_text})

        return jsonify({"response": response_text})

    except Exception as e:
        traceback.print_exc()
        return jsonify({"response": f"🚨 Server error: {str(e)}"}), 500


@app.route("/set_role", methods=["POST"])
def set_role():
    """
    Request JSON:
      { "role": "<HR|Tech Lead|...>", "difficulty": "<easy|medium|hard>" }
    """
    global system_role, difficulty, chat, local_history
    try:
        data = request.get_json(force=True) or {}
        role = (data.get("role") or "Interview Coach").strip()
        difficulty = (data.get("difficulty") or "medium").strip().lower()
        system_role = f"You are an AI Interview Coach acting as a {role}. Keep responses suitable for interviews; difficulty: {difficulty}."

        # restart chat with new system prompt
        chat = model.start_chat(history=[{"role": "system", "parts": [system_role]}])
        local_history = [{"role": "system", "message": system_role}]

        return jsonify({"response": f"✅ Role set to '{role}' and difficulty '{difficulty}'."})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"response": f"🚨 Error in set_role: {str(e)}"}), 500


@app.route("/clear", methods=["POST"])
def clear_history():
    global chat, local_history
    try:
        chat = model.start_chat(history=[{"role": "system", "parts": [system_role]}])
        local_history = [{"role": "system", "message": system_role}]
        return jsonify({"response": "🗑️ Chat history cleared."})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"response": f"🚨 Error clearing history: {str(e)}"}), 500


@app.route("/history", methods=["GET"])
def get_history():
    return jsonify({"history": local_history})


@app.route("/download_history", methods=["GET"])
def download_history():
    try:
        buffer = io.BytesIO()
        c = canvas.Canvas(buffer, pagesize=letter)
        width, height = letter
        c.setFont("Helvetica", 12)
        y = height - 50

        for item in local_history:
            role_label = item["role"].upper()
            raw_text = f"{role_label}: {item['message']}"
            wrapped = textwrap.wrap(raw_text, width=90)
            for line in wrapped:
                if y < 70:
                    c.showPage()
                    c.setFont("Helvetica", 12)
                    y = height - 50
                c.drawString(40, y, line)
                y -= 16

        c.save()
        buffer.seek(0)
        return send_file(buffer, as_attachment=True, download_name="interview_chat.pdf", mimetype="application/pdf")
    except Exception as e:
        traceback.print_exc()
        return jsonify({"response": f"🚨 Error generating PDF: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
