# Voice agent

Orquestrador determinístico da entrevista e contratos locais STT–LLM–TTS.

O módulo atual usa somente providers fake e dados sintéticos. A integração LiveKit real
permanece bloqueada até autorização de credenciais sandbox.

```powershell
$env:PYTHONPATH = "."
python -m pytest tests
```
