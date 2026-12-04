# Picker attendance - Streamlit dashboard

A website for supervisors. Same data as the Android app, read from your Supabase project.
It signs in with an admin picker code + PIN and only uses the PUBLISHABLE key.

## Put it online (free, Streamlit Community Cloud)

1. Put this folder in a GitHub repository (github.com > New repository > Add file > Upload files).
   Upload `app.py`, `requirements.txt` and `.streamlit/config.toml`.
   Do NOT upload a real `secrets.toml`.
2. Go to https://share.streamlit.io, sign in with GitHub, click **Create app**.
3. Pick the repository, branch `main`, main file `app.py`.
4. Open **Advanced settings > Secrets** and paste:

       SUPABASE_URL = "https://YOUR-PROJECT.supabase.co"
       SUPABASE_KEY = "sb_publishable_YOUR-KEY"
       EMAIL_DOMAIN = "pickers.example.com"

5. Click **Deploy**. You get a link like `https://your-name.streamlit.app`.

Attendance data needs an admin sign-in either way. In App settings > Sharing you can also
make the app private so strangers cannot even see the sign-in page.

## Run on your own computer

    pip install -r requirements.txt
    copy .streamlit\secrets.toml.example .streamlit\secrets.toml     (then edit it)
    streamlit run app.py
