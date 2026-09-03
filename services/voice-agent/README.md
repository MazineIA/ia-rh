# Voice agent

Orquestrador determinístico da entrevista e contratos locais STT–LLM–TTS.

O orquestrador possui providers fake para testes determinísticos. `agent.py` é o entrypoint
LiveKit Cloud do smoke-test controlado, executado apenas com dados sintéticos, sem gravação,
scoring ou decisão de contratação.

```powershell
$env:PYTHONPATH = "."
python -m pytest tests
```

Implantação sandbox, a partir deste diretório:

```powershell
lk cloud auth
lk agent create
```
