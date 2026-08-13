# ByteOS OTA-Server - laeuft auf jedem Hoster, der Docker versteht.
# Kein pip, keine Fremdbibliotheken - nur Python-Standardbibliothek.
FROM python:3.12-slim

WORKDIR /app
COPY server.py .

# Hochgeladene APKs und das Manifest liegen hier. Wer die Daten ueber
# Neustarts hinweg behalten will, haengt ein Volume auf /app/data.
VOLUME ["/app/data"]

# Der Hoster gibt den Port ueber $PORT vor; lokal Standard 8080.
ENV PORT=8080
EXPOSE 8080

# BYTEOS_OTA_TOKEN wird beim Deploy als Umgebungsvariable gesetzt.
CMD ["python3", "server.py"]
