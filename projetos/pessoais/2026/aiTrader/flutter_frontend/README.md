# Flutter Frontend (Simple Controller)

This folder contains a minimal Flutter UI that controls the Flask API in `api.py`.

## 1) Create Flutter project files

If this is the first time using this folder, run:

```bash
cd flutter_frontend
flutter create .
```

Then keep/overwrite `lib/main.dart` and `pubspec.yaml` with the files in this repo.

## 2) Install dependencies

```bash
flutter pub get
```

## 3) Run

```bash
flutter run
```

Set API URL in the app:
- Desktop/Web (same machine): `http://127.0.0.1:5000`
- Android emulator: `http://10.0.2.2:5000`

## 4) Backend

In the project root:

```bash
python api.py
```

Available API routes:
- `GET /bot/status`
- `POST /bot/start`
- `POST /bot/stop`
- `POST /bot/run-once`
