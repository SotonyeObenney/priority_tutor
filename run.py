from app import create_app
import os
cert_path = os.path.join(os.path.dirname(__file__), "localhost.pem")
key_path = os.path.join(os.path.dirname(__file__), "localhostkey.pem")


app = create_app()
if __name__ == '__main__':
    app.run(debug=False, ssl_context=(cert_path, key_path))
