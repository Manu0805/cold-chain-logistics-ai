# Start here: run it free

You need one free API key. No Docker, AWS or credit card.

## 1. Get a free AI key

1. Sign up at [console.groq.com](https://console.groq.com).
2. Open **API Keys**, create one and copy it.

The free plan has daily limits, and Groq changes them. One question uses about 2 to 4 requests. Your limits are shown in the Groq console.

## 2. Put it online with Streamlit

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with your GitHub account.
2. Choose **Create app**, then your repository, branch `main`, and main file `src/ui.py`.
3. Open **Advanced settings**. Choose Python **3.12** and paste this into **Secrets**, with your own values:

   ```toml
   GROQ_API_KEY = "your key"
   AUDIT_PASSWORD = "a password you choose"
   ```

4. Choose **Deploy**.

Anyone with the link can ask questions and use up your free limit. The hosted audit log is cleared whenever Streamlit restarts the app.

## Or run it on your computer

You need [Python 3.12](https://www.python.org/downloads/). In the project folder:

```bash
python -m venv .venv
```

Activate it. On Windows:

```bash
.venv\Scripts\activate
```

On Mac or Linux:

```bash
source .venv/bin/activate
```

Then install, copy `.env.example` to a new file named `.env`, put your key in it, and start:

```bash
pip install -r requirements.txt
```

```bash
streamlit run src/ui.py
```

## Try it

- How many high-risk readings were there in the first 15 days of January 2024? (With the Kaggle data: 274.)
- What is the difference between Tier 1 and Tier 2?
- What is the port congestion index in Miami right now? (It should say there is no Miami data.)
