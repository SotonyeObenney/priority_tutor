from flask_login import login_required, current_user
from flask import  jsonify
from ..models import TutorProfile, User
from . import home
from ..extensions import db


@home.route('/')
def home():
      # return redirect(url_for('auth.login'))
      return jsonify({'test':'The home route is working and the api wrappers is done'})

    #Work on the base.html template and include the navbar in the template.
