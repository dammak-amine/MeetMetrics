# hedha code bch nejmou nrecordiw sout les participants lel voice recognition
import pyaudio
import wave
import os
import re
FRAMES_PER_BUFFER = 3200
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000


filename = "ibrahim3.wav"  
p = pyaudio.PyAudio()

script_dir = os.path.dirname(os.path.abspath(__file__))
parent_folder = os.path.join(script_dir, "people")
os.makedirs(parent_folder, exist_ok=True)
# Existing parent folder
parent_folder = os.path.join(script_dir, "people")

# Extract folder name from filename
base_name = os.path.splitext(filename)[0]     # jhon1
person_name = re.sub(r'\d+$', '', base_name)  # jhon

# Create people/jhon if necessary
folder_path = os.path.join(parent_folder, person_name)
os.makedirs(folder_path, exist_ok=True)

# Final file path
output_file = os.path.join(folder_path, filename)

stream = p.open(
    format=FORMAT,
    channels=CHANNELS,
    rate=RATE,
    input=True,
    frames_per_buffer=FRAMES_PER_BUFFER
)

print("Start recording...")

seconds = 10
frames = []

for i in range(int(RATE / FRAMES_PER_BUFFER * seconds)):
    data = stream.read(FRAMES_PER_BUFFER)
    frames.append(data)

stream.stop_stream()
stream.close()

# Save the sample width before terminating PyAudio
sample_width = p.get_sample_size(FORMAT)

p.terminate()



obj = wave.open(output_file, "wb")
obj.setnchannels(CHANNELS)
obj.setsampwidth(sample_width)
obj.setframerate(RATE)
obj.writeframes(b"".join(frames))
obj.close()