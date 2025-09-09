from flask import Flask, render_template, request, jsonify
import os, requests, logging
from flask import Flask, redirect, url_for
from flask_login import LoginManager, login_required, UserMixin, login_user, logout_user, current_user
from flask import session, flash
from models import db, User, Call, CallOutcome
from werkzeug.security import generate_password_hash, check_password_hash
from flask_migrate import Migrate
from os import environ
from dotenv import load_dotenv
from datetime import datetime, timezone
import base64

global test_mode
test_mode = False
audio_mode = True

login_manager = LoginManager()
app = Flask(__name__)

load_dotenv()

app.secret_key = environ.get('FLASK_SECRET_KEY')
app.config["SQLALCHEMY_DATABASE_URI"] = environ.get('DATABASE_URL')
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)
migrate = Migrate(app, db)
login_manager.init_app(app)
login_manager.login_view = "login"


n8n_webhook_test = os.getenv("N8N_WEBHOOK_TEST")
n8n_webhook_prod = os.getenv("N8N_WEBHOOK_PROD")

n8n_webhook_start_call_test = os.getenv("N8N_WEBHOOK_START_CALL_TEST")

# Simulate user loading from DB
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

@app.route('/start_call', methods=['POST'])
@login_required
def start_call():
    user_id = current_user.id
    mp3_intro_path = "static/agents/paulo/intropaulo1.mp3"

    # Read the mp3 file as binary
    with open(mp3_intro_path, "rb") as f:
        audio_bytes = f.read()

    # Encode to base64
    audio_base64 = base64.b64encode(audio_bytes).decode("utf-8")
    
    #adicionar chamada à base de dados
    call = Call(
        user_id=user_id,
        call_time=datetime.now(timezone.utc),
        duration_seconds=None,  # ainda não sabemos a duração
        transcript=None,  # ainda não temos transcrição
        status="in_progress"  # status inicial
    )
    db.session.add(call)
    db.session.commit()
    
    return jsonify({
        "audioBase64": audio_base64
    })
    

    
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        #print("Username got from the form: ", username)
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if not user:
            flash("No user found.")
            return redirect(url_for('login'))
        if check_password_hash(user.password_hash, password):
            login_user(user)   
            flash('Login successful!')
            print('Login successful')
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid username or password.")
            return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'GET':
        return render_template('register.html')

    if request.method == 'POST':
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("All fields are required.", "warning")
            return redirect(url_for("register"))

        if "@" not in email:
            flash("Invalid email format.", "warning")
            return redirect(url_for("register"))

        existing_user = User.query.filter(
            (User.username == username) | (User.email == email)
        ).first()

        if existing_user:
            flash("Username or email already exists.", "danger")
            return redirect(url_for("register"))

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
        )
        db.session.add(user)
        db.session.commit()

        flash("Account created successfully!", "success")
        return redirect(url_for("login"))




@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))



@app.route('/agent_txt', methods=['GET'])
@login_required
def agent_txt_page():
    return render_template('talk_agent_txt.html', user=current_user)


@app.route('/test_mode_toggle', methods=['POST'])
@login_required
def test_mode_toggle():
    global test_mode
    test_mode = not test_mode
    print(f"Test mode is now {'enabled' if test_mode else 'disabled'}")
    return jsonify({"test_mode": test_mode})

@app.route('/toggle_audio_mode', methods=['POST'])
@login_required
def audio_mode_toggle():

    global audio_mode
    audio_mode = not audio_mode
    print(f"Audio mode is now {'enabled' if audio_mode else 'disabled'}")
    return jsonify({"audio_mode": audio_mode})


@app.route('/agent_txt', methods=['POST'])
@login_required
def agent_txt_api():
    print('User id is', current_user.id)

    if test_mode:
        n8n_webhook = n8n_webhook_test
    else:
        n8n_webhook = n8n_webhook_prod
        
        
    try:
        data = request.get_json(force=True)
        user_input = data.get('text', '').strip()

        if not user_input:
            return jsonify({
                "answer": "Input cannot be empty.",
                "audioBase64": None
            }), 400

        # ✅ Payload simples - deixa n8n gerenciar o histórico
        payload = {
            "session_id": str(current_user.id),
            "text": user_input
        }
        
        print("Payload to n8n:", payload)
        
        r = requests.post(n8n_webhook, json=payload, timeout=60)
        #print("n8n response status:", r.status_code)
        #print("n8n response text:", r.text)
        print("erro raise for status" , r.raise_for_status())
        n8n_response = r.json()
    

        #print("n8n response:", n8n_response)
        bot_answer = n8n_response.get("resposta_ai", "Desculpa, não percebi.")
        audio_base64 = n8n_response.get("audioBase64", None)

        print("Resposta ai:", bot_answer)
        print("Audio base64 (first 100 chars):", (audio_base64 or "")[:100])

        return jsonify({
            "answer": bot_answer,
            "audioBase64": audio_base64
        })

    except Exception as e:
        print(f"Error: {e}")
        return jsonify({
            "answer": "There was an error processing your request.",
            "audioBase64": None
        }), 500
        


# ADD THIS NEW ROUTE for audio processing
@app.route('/agent_audio', methods=['POST'])
@login_required
def agent_audio():
    print('Audio request from user id:', current_user.id)
   
    if test_mode:
        n8n_webhook = n8n_webhook_test
    else:
        n8n_webhook = n8n_webhook_prod
    
    try:
        # Check if audio file was uploaded
        if 'audio' not in request.files:
            return jsonify({
                "answer": "No audio file received.",
                "audioBase64": None,
                "transcript": None
            }), 400

        audio_file = request.files['audio']
        if audio_file.filename == '':
            return jsonify({
                "answer": "Empty audio file.",
                "audioBase64": None,
                "transcript": None
            }), 400

        # Get language parameter (optional)
        lang = request.form.get('lang', 'pt-PT')
        
        # ✅ CONVERT SPEECH TO TEXT FIRST
        transcript = speech_to_text(audio_file, lang)
        
        if not transcript or transcript.strip() == "":
            return jsonify({
                "answer": "Não consegui perceber o que disse. Tente novamente.",
                "audioBase64": None,
                "transcript": ""
            }), 400
        
        print(f"Transcript: {transcript}")
        
        # ✅ NOW SEND THE TEXT TO N8N (same as your existing text flow)
        payload = {
            "session_id": str(current_user.id),
            "text": transcript
        }
        
        print("Sending transcript to n8n:", payload)
        
        # Use the same webhook as your text route
        r = requests.post(n8n_webhook, json=payload, timeout=60)
        print("n8n response status:", r.status_code)
        #print("n8n response text:", r.text)
        r.raise_for_status()
        
        n8n_response = r.json()
        
        # Extract response data
        bot_answer = n8n_response.get("resposta_ai", "Desculpa, não percebi.")
        response_audio_base64 = n8n_response.get("audioBase64", None)
        print("Audio base64 (first 100 chars):", (response_audio_base64 or "")[:100])
        print("Resposta ai:", bot_answer)
        
        return jsonify({
            "resposta_ai": bot_answer,
            "audioBase64": response_audio_base64,
            "transcript": transcript
        })
        
    except Exception as e:
        print(f"Error processing audio: {e}")
        return jsonify({
            "answer": "There was an error processing your audio.",
            "audioBase64": None,
            "transcript": None
        }), 500


from io import BytesIO
import os

def speech_to_text(audio_file, lang='pt-PT'):
    """
    Converte áudio (Flask FileStorage) em texto via OpenAI Whisper.
    Retorna string transcript ou None.
    """
    try:
        import openai

        openai_api_key = os.getenv("OPENAI_API_KEY")
        if not openai_api_key:
            print("No OpenAI API key found")
            return None

        client = openai.OpenAI(api_key=openai_api_key)

        # Garantir que estamos no início e ler todos os bytes
        audio_file.stream.seek(0)
        audio_bytes = audio_file.read()  # lê do FileStorage

        # Wrap em BytesIO
        audio_io = BytesIO(audio_bytes)
        audio_io.name = audio_file.filename or "audio.webm"  # opcional mas recomendável

        # Whisper espera código de língua tipo 'pt'
        language_code = lang.split('-')[0].lower()

        response = client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_io,
            language=language_code
        )

        # openai>=1.x: resposta tem .text
        return getattr(response, "text", None)

    except Exception as e:
        print(f"Speech-to-text error: {e}")
        return None
    
@app.route('/')
@login_required
def dashboard():
    appointments_count = Call.query.filter_by(
    user_id=current_user.id,
    outcome=CallOutcome.APPOINTMENT_SCHEDULED
    ).count()
    
    return render_template(
        'dashboard.html',
         appointments_count=appointments_count
    )
        


if __name__ == '__main__':
    logging.getLogger('werkzeug').setLevel(logging.WARNING)
    app.run(host="0.0.0.0", port=5000, debug=True, threaded=True)
