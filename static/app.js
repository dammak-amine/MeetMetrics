const $ = (id) => document.getElementById(id);
let currentRecording = null;
let recorder = null;
let recordingParts = [];
let recordingUrl = null;
let timerHandle = null;
let recordedBlob = null;
let toastHandle;
let maxUploadMB = 200;
let maxAudioSeconds = 7200;
let uploadGeneration = 0;
let filePreviewUrl = null;

function notify(message, error = false) {
  const box = $('toast'); box.textContent = message; box.className = `toast${error ? ' error' : ''}`; box.hidden = false;
  clearTimeout(toastHandle); toastHandle = setTimeout(() => box.hidden = true, 4200);
}
async function api(url, options = {}) {
  const response = await fetch(url, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`);
  return body;
}
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function formatTime(seconds) {
  const sec = Math.floor(seconds || 0); return `${String(Math.floor(sec / 60)).padStart(2,'0')}:${String(sec % 60).padStart(2,'0')}`;
}
async function refreshDashboard() {
  const [health, data, speakerData] = await Promise.all([api('/api/health'), api('/api/dashboard'), api('/api/speakers')]);
  $('status').innerHTML = '<span class="pulse"></span> Service online';
  $('speakerCount').textContent = data.speaker_count;
  $('recordingCount').textContent = data.recordings.length;
  $('transcriptCount').textContent = data.transcripts.length;
  maxUploadMB = health.max_upload_mb || 200;
  maxAudioSeconds = health.max_audio_seconds || 7200;
  $('limitText').textContent = `${maxUploadMB} MB`;
  $('recordingList').innerHTML = data.recordings.length ? data.recordings.map(x => `<div class="file-item"><a href="/api/files/recordings/${encodeURIComponent(x)}" target="_blank">${escapeHtml(x)}</a><small>${escapeHtml(x.split('.').pop().toUpperCase())}</small></div>`).join('') : '<small class="helper">No recordings yet.</small>';
  $('transcriptList').innerHTML = data.transcripts.length ? data.transcripts.map(x => `<div class="file-item"><a href="/api/files/transcripts/${encodeURIComponent(x)}" target="_blank">${escapeHtml(x)}</a><small>TXT</small></div>`).join('') : '<small class="helper">No transcripts yet.</small>';
  $('speakerList').innerHTML = speakerData.speakers.length ? speakerData.speakers.map(s => `<div class="speaker-item"><span>${escapeHtml(s.name)}</span><small>${s.sample_count} WAV sample${s.sample_count === 1 ? '' : 's'}</small></div>`).join('') : '<small class="helper">No speaker samples enrolled yet.</small>';
}
async function uploadBlob(blob, filename, generation) {
  const form = new FormData(); form.append('file', blob, filename);
  const result = await api('/api/audio/upload', {method:'POST', body:form});
  if (generation !== uploadGeneration) return result;
  currentRecording = result.recording_id;
  $('selectedAudio').textContent = `${currentRecording} · ${formatTime(result.duration)} · ready to process`;
  $('processButton').disabled = false;
  refreshDashboard().catch(e => notify(`Uploaded, but dashboard refresh failed: ${e.message}`, true));
  return result;
}
function selectFile(file) {
  if (!file) return;
  const generation = ++uploadGeneration;
  currentRecording = null; $('processButton').disabled = true;
  if (!/\.(wav|flac|ogg)$/i.test(file.name)) { notify('Choose a WAV, FLAC, or OGG file.', true); return; }
  if (file.size > maxUploadMB * 1024 * 1024) { notify(`The selected file exceeds the ${maxUploadMB} MB limit.`, true); return; }
  if (filePreviewUrl) URL.revokeObjectURL(filePreviewUrl);
  filePreviewUrl = URL.createObjectURL(file); $('filePreview').src = filePreviewUrl; $('filePreview').hidden = false;
  $('fileMeta').textContent = `${file.name} · ${(file.size / 1048576).toFixed(1)} MB`;
  $('selectedAudio').textContent = `Uploading ${file.name}…`;
  uploadBlob(file, file.name, generation).then(() => {
    if (generation === uploadGeneration) notify('Audio uploaded and ready to process.');
  }).catch(e => {
    if (generation === uploadGeneration) { currentRecording = null; $('processButton').disabled = true; $('selectedAudio').textContent = 'Upload failed.'; notify(e.message, true); }
  });
}
$('audioFile').addEventListener('change', e => selectFile(e.target.files[0]));
const dropzone = $('dropzone');
dropzone.addEventListener('dragover', e => {e.preventDefault();dropzone.classList.add('dragover');});
dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
dropzone.addEventListener('drop', e => {e.preventDefault();dropzone.classList.remove('dragover');selectFile(e.dataTransfer.files[0]);});

$('recordStart').addEventListener('click', async () => {
  try {
    uploadGeneration++; currentRecording = null; $('processButton').disabled = true;
    $('selectedAudio').textContent = 'Recording audio…';
    const stream = await navigator.mediaDevices.getUserMedia({audio:true});
    recordingParts = []; recorder = new MediaRecorder(stream);
    const activeRecorder = recorder;
    const parts = recordingParts;
    activeRecorder.ondataavailable = e => { if(e.data.size) parts.push(e.data); };
    activeRecorder.onstop = async () => {
      stream.getTracks().forEach(t => t.stop()); clearInterval(timerHandle);
      $('recordLabel').textContent = 'Preparing audio preview…';
      try {
        const webm = new Blob(parts, {type: activeRecorder.mimeType || 'audio/webm'});
        const context = new AudioContext(); const decoded = await context.decodeAudioData(await webm.arrayBuffer());
        const pcm = new Float32Array(decoded.length);
        for(let c=0;c<decoded.numberOfChannels;c++) {
          const channel = decoded.getChannelData(c);
          for(let i=0;i<channel.length;i++) pcm[i] += channel[i] / decoded.numberOfChannels;
        }
        recordedBlob = encodeWav(pcm, decoded.sampleRate);
        if(recordingUrl) URL.revokeObjectURL(recordingUrl);
        recordingUrl = URL.createObjectURL(recordedBlob); $('preview').src=recordingUrl; $('preview').hidden=false;
        $('uploadRecorded').hidden=false; $('recordLabel').textContent='Recording ready'; $('recordIndicator').classList.remove('recording');
        $('recordTimer').textContent=`${formatTime(decoded.duration)} · WAV preview ready`;
        await context.close();
      } catch(e) { $('recordLabel').textContent='Could not prepare recording'; notify('The browser could not decode this recording. Try uploading a WAV file.', true); }
      finally { $('recordStart').disabled=false; }
    };
    activeRecorder.start(); let started=Date.now(); $('recordStart').disabled=true; $('recordStop').disabled=false;
    $('recordIndicator').classList.add('recording'); $('recordLabel').textContent='Recording…';
    timerHandle=setInterval(()=> {
      const elapsed=(Date.now()-started)/1000;
      $('recordTimer').textContent=`${formatTime(elapsed)} · Click stop when finished`;
      if(elapsed>=maxAudioSeconds && activeRecorder.state!=='inactive') {
        activeRecorder.stop(); $('recordStop').disabled=true;
        notify('Maximum recording duration reached.');
      }
    },1000);
  } catch(e) { $('selectedAudio').textContent = 'Microphone unavailable.'; notify(`Microphone access failed: ${e.message}`, true); }
});
$('recordStop').addEventListener('click', () => {
  if(recorder && recorder.state !== 'inactive') recorder.stop();
  $('recordStop').disabled=true;
});
$('uploadRecorded').addEventListener('click', async () => {
  if(!recordedBlob) return;
  const generation = ++uploadGeneration;
  currentRecording = null; $('processButton').disabled = true;
  $('selectedAudio').textContent = 'Uploading browser recording…';
  $('uploadRecorded').disabled=true;
  try {
    await uploadBlob(recordedBlob, 'browser-recording.wav', generation);
    if(generation===uploadGeneration) notify('Recording uploaded and ready to process.');
  } catch(e) {
    if(generation===uploadGeneration) { $('selectedAudio').textContent = 'Upload failed.'; notify(e.message, true); }
  }
  finally { $('uploadRecorded').disabled=false; }
});
function encodeWav(samples, sampleRate) {
  const buffer=new ArrayBuffer(44+samples.length*2), view=new DataView(buffer); let p=0;
  const write=(s)=>{for(let i=0;i<s.length;i++)view.setUint8(p++,s.charCodeAt(i));};
  write('RIFF');view.setUint32(p,36+samples.length*2,true);p+=4;write('WAVE');write('fmt ');view.setUint32(p,16,true);p+=4;view.setUint16(p,1,true);p+=2;view.setUint16(p,1,true);p+=2;view.setUint32(p,sampleRate,true);p+=4;view.setUint32(p,sampleRate*2,true);p+=4;view.setUint16(p,2,true);p+=2;view.setUint16(p,16,true);p+=2;write('data');view.setUint32(p,samples.length*2,true);p+=4;
  for(let i=0;i<samples.length;i++,p+=2){const s=Math.max(-1,Math.min(1,samples[i]));view.setInt16(p,s<0?s*32768:s*32767,true);}
  return new Blob([view],{type:'audio/wav'});
}

$('processButton').addEventListener('click', async () => {
  const operations=[...document.querySelectorAll('input[name="operation"]:checked')].map(x=>x.value);
  if(!currentRecording || !operations.length){notify('Select an audio file and at least one operation.',true);return;}
  $('processButton').disabled=true;$('jobState').hidden=false;$('jobState').className='job-state';$('jobState').textContent='Adding your job to the audio processing queue…';$('results').hidden=true;
  try {
    const queued=await api('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({recording_id:currentRecording,operations})});
    let job;
    do { await new Promise(r=>setTimeout(r,1400)); job=await api(`/api/jobs/${queued.job_id}`); $('jobState').textContent=job.status==='queued'?'Waiting for available processing capacity…':'Processing audio. Larger files can take several minutes…'; } while(job.status==='queued'||job.status==='running');
    if(job.status==='failed') throw new Error(job.error||'Audio processing failed.');
    renderResults(job.result);$('jobState').textContent='Processing complete.';notify('Audio processing completed.');await refreshDashboard();
  } catch(e) {$('jobState').classList.add('error');$('jobState').textContent=e.message;notify(e.message,true);}
  finally {$('processButton').disabled=!currentRecording;}
});
function renderResults(result) {
  const ops=result.operations;let html='';
  if(ops.transcription){const t=ops.transcription;html+=`<article class="result-card"><h3>Transcription${t.language?` · ${escapeHtml(t.language)}${t.language_probability!=null?` (${Math.round(t.language_probability*100)}%)`:''}`:''}</h3><p class="result-meta">${t.duration?`${Number(t.duration).toFixed(1)} seconds · `:''}${t.segments.length} speech segments ${t.transcript_file?`· <a class="text-link" href="/api/files/transcripts/${encodeURIComponent(t.transcript_file)}" target="_blank">Open transcript file</a>`:''}</p>${t.segments.length?t.segments.map(s=>`<div class="transcript-line"><span class="timestamp">${formatTime(s.start)}</span><span class="speaker-tag ${s.speaker==='Unknown'?'unknown':''}">${s.speaker?escapeHtml(s.speaker):'Speech'}${s.score!=null?`<span class="confidence">${Number(s.score).toFixed(2)}</span>`:''}</span><span>${escapeHtml(s.text)}</span></div>`).join(''):'<p>No speech segments detected.</p>'}</article>`;}
  if(ops.vad){const v=ops.vad;html+=`<article class="result-card"><h3>Voice activity detection</h3><p class="result-meta">${v.segments.length} intervals · ${Number(v.speech_duration).toFixed(1)} s speech of ${Number(v.duration).toFixed(1)} s</p><img class="vad-image" src="/api/files/vad/${encodeURIComponent(v.plot)}" alt="VAD waveform plot"><div>${v.segments.map(s=>`<div class="vad-segment"><span>${formatTime(s.start)} – ${formatTime(s.end)}</span><span>${Number(s.duration).toFixed(2)} s</span><span>Segment ${s.index}</span><audio controls preload="none" src="/api/vad-segments/${encodeURIComponent(v.segment_directory)}/${encodeURIComponent(s.file)}"></audio></div>`).join('')||'<p>No speech intervals detected.</p>'}</div></article>`;}
  $('results').innerHTML=html;$('results').hidden=false;
}
$('enrollForm').addEventListener('submit', async e=>{
  e.preventDefault();const files=$('speakerFiles').files;if(!files.length){notify('Choose at least one WAV sample.',true);return;}
  const form=new FormData();form.append('name',$('speakerName').value.trim());for(const f of files)form.append('files',f);
  const button=e.currentTarget.querySelector('button');button.disabled=true;button.textContent='Validating and saving…';
  try {const r=await api('/api/speakers/enroll',{method:'POST',body:form});notify(`Added ${r.saved_samples.length} sample(s) for ${r.speaker}.`);e.currentTarget.reset();await refreshDashboard();}
  catch(err){notify(err.message,true);}finally{button.disabled=false;button.textContent='Add samples';}
});
$('refresh').addEventListener('click',()=>refreshDashboard().then(()=>notify('Workspace refreshed.')).catch(e=>notify(e.message,true)));
refreshDashboard().catch(e=>{$('status').textContent='Service unavailable';notify(e.message,true);});
