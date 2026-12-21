# MeetMetrics

### Understand who speaks, how long they speak, and how meetings unfold.

MeetMetrics is a Docker-based meeting recording and audio analysis platform designed to identify meeting participants, analyze their speaking activity, and provide insights into individual participation.

By combining speech transcription, speaker identification, and Voice Activity Detection (VAD), MeetMetrics helps users understand how speaking time is distributed across a meeting.

---

## Overview

Meetings involve multiple participants, but understanding how much each person contributes can be difficult.

MeetMetrics addresses this by processing meeting recordings and analyzing individual speaking activity.

The application provides a local web interface where users can record meetings or upload existing audio files, select analysis operations, and review the generated results.

The platform combines audio processing and speaker recognition to associate speech segments with enrolled participants and analyze their speaking duration.

## Features

- **Meeting Recording:** Record meetings directly through the browser microphone or upload existing audio recordings.
- **Speaker Identification:** Identify likely participants using enrolled voice samples and speaker embeddings.
- **Speaking Time Analysis:** Measure individual speaking duration and analyze how speaking time is distributed among participants.
- **Speech Transcription:** Convert meeting audio into text with timestamped speech segments using Faster-Whisper.
- **Voice Activity Detection:** Detect speech intervals and separate audio into individual speech segments.
- **Audio Visualization:** Generate waveform plots and visual representations of detected speech intervals.
- **Speaker Enrollment:** Register participants using their WAV voice samples.
- **Local Data Storage:** Store recordings, transcripts, enrolled voice samples, and analysis outputs locally.
- **Docker Deployment:** Run the application in an isolated Docker environment.

## How It Works

MeetMetrics follows a straightforward processing workflow:

1. Record a meeting or upload an existing audio file.
2. Select the desired audio analysis operations.
3. Process the recording using the selected components.
4. Transcribe speech and identify likely speakers.
5. Analyze speaking activity and individual speaking duration.
6. Review the generated results.

## Architecture

```mermaid
flowchart TD
    User[User]
    Browser[Web Interface]
    API[FastAPI Application]

    User --> Browser
    Browser -->|Recording / Audio Upload| API

    API --> ASR[Speech Transcription]
    API --> VAD[Voice Activity Detection]
    API --> SID[Speaker Identification]

    ASR --> Segments[Timestamped Speech Segments]
    SID --> Samples[Enrolled Speaker Samples]

    Segments --> Analytics[Speaking Time Analysis]
    Samples --> SID

    Analytics --> Results[Meeting Analysis Results]

    API --> Storage[(Local Data Storage)]
    Results --> Browser
```

See [Architecture Documentation](docs/architecture.md) for more details.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Web Server | Uvicorn |
| Speech Transcription | Faster-Whisper |
| Speaker Identification | SpeechBrain, ECAPA |
| Voice Activity Detection | Librosa |
| Audio Processing | NumPy, SoundFile |
| Visualization | Matplotlib |
| Frontend | HTML, CSS, JavaScript |
| Containerization | Docker, Docker Compose |

## Project Structure

```text
MeetMetrics/
├── app.py
├── main.py
├── transcribe.py
├── identify.py
├── vad_web.py
├── vad_demo.py
├── record_meet.py
├── record.py
│
├── static/
│   └── index.html
│
├── docs/
│   └── architecture.md
│
├── recordings/       # Runtime meeting recordings
├── people/           # Enrolled speaker samples
├── transcripts/      # Generated transcripts
├── vad_output/       # VAD plots and extracted clips
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── .gitignore
├── .dockerignore
├── README.md
├── CONTRIBUTING.md
└── SECURITY.md
```

Runtime directories may be created automatically or mounted through Docker Compose.

## Installation

### Prerequisites

- Docker Engine
- Docker Compose plugin
- Internet connection for initial model downloads
- Sufficient RAM and disk space for CPU-based audio processing

### Run with Docker

Clone the repository:

```bash
git clone https://github.com/dammak-amine/MeetMetrics.git
cd MeetMetrics
```

Create the environment configuration:

```bash
cp .env.example .env
```

Configure `APP_UID` and `APP_GID` in `.env` if necessary to match the host user's numeric IDs.

Create the runtime directories:

```bash
mkdir -p recordings transcripts people vad_output
```

Build and start the application:

```bash
docker compose up --build -d
```

### Access the Application

Open the following address in your browser:

**Web Interface**

http://localhost:8000

**API Documentation**

http://localhost:8000/docs

By default, Docker Compose binds the application to `127.0.0.1`, keeping it accessible locally.

### Stop the Application

```bash
docker compose down
```

Persistent data and the model cache are retained.

## Configuration

The application supports the following environment variables:

| Variable | Default | Description |
|---|---|---|
| `WEB_PORT` | `8000` | Local web application port |
| `MAX_UPLOAD_MB` | `200` | Maximum audio upload size |
| `MAX_AUDIO_SECONDS` | `7200` | Maximum accepted audio duration |
| `APP_UID` | `1000` | Container user ID |
| `APP_GID` | `1000` | Container group ID |

Configuration is managed through `.env`.

Do not commit your `.env` file or include credentials and private information in the repository.

## Speaker Identification

MeetMetrics uses SpeechBrain with ECAPA speaker embeddings to compare speech segments against previously enrolled voice samples.

The enrollment process stores WAV samples for each participant.

During analysis:

1. Voice embeddings are extracted from enrolled samples.
2. A representative voiceprint is generated for each participant.
3. Speech segments are compared against the enrolled voiceprints.
4. Similarity scores are used to determine the most likely speaker.
5. Uncertain matches are classified as `Unknown`.

Speaker identification is similarity-based and should not be considered guaranteed identity verification.

## Speaking Time Analysis

One of the main objectives of MeetMetrics is understanding individual participation during meetings.

Using timestamped speech segments and speaker identification results, the application can analyze how much time each participant spends speaking.

This provides a way to examine speaking-time distribution and understand participation throughout a meeting.

Results depend on the accuracy of transcription, speaker identification, and speech segmentation.

## Voice Activity Detection

MeetMetrics uses an energy-based VAD implementation built with Librosa.

It detects speech intervals and generates:

- Detected speech intervals.
- Extracted audio segments.
- Waveform visualizations.

The current implementation uses energy-based detection rather than a machine-learning speech classifier.

## Data Storage

The application stores its generated data locally:

| Directory | Purpose |
|---|---|
| `recordings/` | Meeting audio recordings |
| `transcripts/` | Generated transcription files |
| `people/` | Enrolled speaker voice samples |
| `vad_output/` | VAD visualizations and audio segments |

These directories may contain sensitive information and should not be committed to GitHub.

Back up important data securely.

## Security & Privacy

MeetMetrics processes potentially sensitive meeting recordings and voice samples.

Important considerations:

- The application does not currently implement user authentication.
- Keep the default local-only network binding.
- Treat enrolled voice samples as sensitive biometric data.
- Obtain appropriate consent before recording or processing participants' voices.
- Restrict access to local storage and generated transcripts.
- Do not expose the application directly to public networks without implementing appropriate access controls.

See [SECURITY.md](SECURITY.md) for security reporting information.

## Limitations

- Audio processing runs on CPU and may take time depending on recording length and available resources.
- Speaker identification depends on the quality of enrolled voice samples.
- Background noise and overlapping speech may affect identification accuracy.
- VAD may miss quiet speech or detect non-speech sounds.
- The current job queue and job state are stored in application memory.
- Authentication and multi-user isolation are not implemented.
- First-run model downloads require internet access.

## Roadmap

Potential future improvements:

- Enhanced speaker identification accuracy.
- More detailed meeting participation analytics.
- Improved visualization of speaking-time distribution.
- Speaker activity timeline.
- Meeting history and management.
- Exportable meeting analysis reports.
- Automated testing and CI/CD integration.
- Authentication and improved access control.

## Contributing

Contributions, suggestions, and improvements are welcome.

Please read [CONTRIBUTING.md](CONTRIBUTING.md) before submitting changes.

Do not submit private meeting recordings, speaker samples, transcripts, or credentials.

## License

See the repository's LICENSE file for licensing terms.

## Author

**Amine Dammak**

GitHub: [@dammak-amine](https://github.com/dammak-amine)

---

*MeetMetrics — Making meeting participation measurable.*
