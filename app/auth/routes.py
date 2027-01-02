from flask import current_app, request, jsonify
from . import auth 
from ..extensions import db, limiter
from ..models import User, University
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf import FlaskForm
from flask_wtf.csrf import generate_csrf
from wtforms import StringField, SubmitField, EmailField, PasswordField
from wtforms.validators import DataRequired #You can also add some length of characters
import resend, os
from flask_login import login_user, login_required
from flask_login import logout_user, current_user
from .helpers import validate_password
from .tokens import read_reset_token, make_reset_token


# WTF-Forms

class LoginForm(FlaskForm):
  email = EmailField('email', validators=[DataRequired()])
  password = PasswordField('password')

class RegisterForm(FlaskForm):
    full_name = StringField('Full Name', validators=[DataRequired()])
    email = EmailField('Email', validators=[DataRequired()])
    password = PasswordField('Password')
    confirm_password = PasswordField('Confirm Password')
    faculty = StringField('Faculty', validators=[DataRequired()])
    department = StringField('Department', validators=[DataRequired()])

@auth.route("/me")
@login_required
def me():
    return jsonify({
              "user": {"id": current_user.id, 
                       "email": current_user.email, 
                       "full_name": current_user.full_name, 
                       "is_tutor": current_user.is_tutor, 
                       "is_admin":current_user.is_admin, "university": current_user.university.name
                       , "avatar_filename": current_user.avatar_filename}
          }), 200 
   


@auth.route('/register', methods=['POST', 'GET'])
def register():
    if request.method == "GET":
           universities = University.query.all()
           return jsonify({"universities":[{
              "university_id": uni.id,
              "university_name": uni.name
              } for uni in universities]}), 200
   
    data = request.get_json(silent=True)

    if not data:
      return jsonify({"error": "Invalid or missing JSON body"}), 400
    

    register_form = RegisterForm()

    email = data.get('email')
    password = data.get('password')
    confirm_password = data.get('confirm_password')
    full_name = data.get('full_name')
    faculty = data.get('faculty')
    department = data.get('department')
    level = data.get('level')
    university_id = data.get('university_id')



   

    if not email or not password or not full_name:
      return jsonify({'error':'All fields are required.'}), 400

    #PASSWORD CHECKING
    is_valid, reason = validate_password(password, confirm_password)
    if not is_valid:
        return jsonify({'error':reason}), 400

    

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'email has already been registered'}), 409

    if register_form.validate_on_submit():

      try:
          university_id = int(university_id)
          level = int(level)
      except (TypeError, ValueError):
        return jsonify({'error': 'Level and university must be valid selections.'}), 409

      new_user = User(
          email=email,
          password_hash=generate_password_hash(password),
          full_name=full_name,
          faculty=faculty,
          department=department,
          level=level,
          university_id=university_id,
          is_student=True,
          is_tutor=False,
          is_admin=False
      )

      db.session.add(new_user)
      db.session.commit()
      return jsonify({
          "message": "Registration successful.",
          "user": {"id": new_user.id, "email": new_user.email, "full_name": new_user.full_name}
      }), 201
    else:
      return jsonify({"error":"invalid credentials"}), 400



    

@auth.route('/login', methods=['POST'])
def login():

    data = request.get_json(silent=True)
    login_form = LoginForm()
    
    if not data:
      return jsonify({"error": "Invalid or missing JSON body"}), 400
    
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
      return jsonify({"error": "Email and password are required."}), 400

    user = User.query.filter_by(email=email).first()

    if not user:
        return jsonify({"error": "Wrong email or password."}), 401
    
    if not check_password_hash(user.password_hash, password):

        return jsonify({"error": "Wrong email or password."}), 401

    if login_form.validate_on_submit():
      login_user(user)
      return jsonify({
          "message": "Login successful.",
          "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "is_tutor": user.is_tutor}
      }), 200    


@auth.route('/csrf-token', methods=['GET'])
def get_csrf_token():
    return jsonify({"csrf_token": generate_csrf()}), 200


@auth.route('/logout', methods=['POST'])
def logout():
    logout_user()
    return jsonify({"message": "Logged out."}), 200

  
def email_key():
    data = request.get_json(silent=True) or {}
    return str(data.get("email", "")).strip().lower()



@auth.route('/forgot-password', methods=['POST'])
@limiter.limit("3 per hour", key_func=email_key)
def forgot_password():
  data = request.get_json(silent=True)
  user_email = data.get('email')
  

  user = User.query.filter_by(email=user_email).first()
  if user:
    token = make_reset_token(user)
    user_name = user.full_name
    app_name = "Priority Tutor"
    expiry_minutes = "30"
    base = current_app.config["FRONTEND_BASE_URL"]
    reset_url = f"{base}/reset-password?token={token}"


    resend.api_key = os.environ["EMAIL_PROVIDER_API_KEY"]
    
    r = resend.Emails.send({
      "from": "onboarding@resend.dev",
      "to": f"{user_email}",
      "subject": "Reset your password for Priority Tutor",
      "html": f"""<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px; color: #1a1a1a;">
    <h2 style="font-size: 20px; margin-bottom: 16px;">Reset your password</h2>
    <p style="font-size: 15px; line-height: 1.5; margin-bottom: 20px;">
      Hi {user_name}, we received a request to reset your password for <strong>{app_name}</strong>. Click the button below to choose a new one:
    </p>
    <a href="{reset_url}" style="display: inline-block; background-color: #111827; color: #ffffff; text-decoration: none; padding: 12px 24px; border-radius: 6px; font-size: 15px; font-weight: 500; margin-bottom: 20px;">
      Reset Password
    </a>
    <p style="font-size: 13px; line-height: 1.5; color: #6b7280; margin-bottom: 12px;">
      This link expires in {expiry_minutes} minutes. If the button doesn't work, copy and paste this link into your browser:<br>
      <a href="{reset_url}" style="color: #4b5563;">{reset_url}</a>
    </p>
    <p style="font-size: 13px; line-height: 1.5; color: #6b7280; margin-top: 24px; border-top: 1px solid #e5e7eb; padding-top: 16px;">
      Didn't request this? You can safely ignore this email—your password won't change.
    </p>
  </div>
  """
    })
  return jsonify({"message": "If the email exists we sent a message."})


 



@auth.route('/reset-password', methods=['POST'])
def reset_password():
  data = request.get_json(silent=True)
  token = data.get("token")
  password = data.get('password')
  confirm_password = data.get('confirm_password')
  user = read_reset_token(token)
  if not user:
    return jsonify({"error": "Invalid or expired link."}), 400

  is_valid, reason = validate_password(password, confirm_password)
  if not is_valid:
    return jsonify({'error':reason}), 400
  
  user.password_hash = generate_password_hash(password)
  db.session.commit()

  return jsonify({"message": "Password updated."}), 200


