# Priority Tutor project rules
- Stack: Flask, SQLAlchemy, Flask-Login, Flask-Migrate, pytest backend; Vite/React frontend.
- Auth uses Flask-Login session cookies, not JWT.
- record_purchase() is called ONLY from the Paystack webhook, never from the browser callback.
- React uses BrowserRouter (JSX API). All fetching goes through api.js.
- Never edit or delete a test just to make it pass. If a test fails, assume the code is wrong first.
- Never read, print, or commit .env files or secrets.
- Explain changes briefly so I can learn from them.