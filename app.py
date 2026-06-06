from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_babel import Babel, _
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
import io

app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///salon.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['BABEL_DEFAULT_LOCALE'] = 'ro'
app.config['BABEL_SUPPORTED_LOCALES'] = ['ro', 'en']
app.secret_key = 'salonapp_secret'

db = SQLAlchemy(app)
babel = Babel(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

def get_locale():
    return request.accept_languages.best_match(['ro', 'en'])

babel.init_app(app, locale_selector=get_locale)

class Admin(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)

class Programare(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nume = db.Column(db.String(100), nullable=False)
    telefon = db.Column(db.String(20), nullable=False)
    serviciu = db.Column(db.String(100), nullable=False)
    data = db.Column(db.String(50), nullable=False)
    ora = db.Column(db.String(10), nullable=False)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Admin, int(user_id))

def trimite_email(destinatar, nume, serviciu, data, ora):
    try:
        EMAIL = 'app_adina26@outlook.com'
        PAROLA = 'olivia1320!'

        msg = MIMEMultipart()
        msg['From'] = EMAIL
        msg['To'] = destinatar
        msg['Subject'] = 'Confirmare programare SalonApp'

        body = f'''Bună {nume}!

Programarea ta a fost confirmată:
- Serviciu: {serviciu}
- Data: {data}
- Ora: {ora}

Te așteptăm!
Echipa SalonApp'''

        msg.attach(MIMEText(body, 'plain'))

        server = smtplib.SMTP('smtp-mail.outlook.com', 587)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(EMAIL, PAROLA)
        server.sendmail(EMAIL, destinatar, msg.as_string())
        server.quit()
        print('Email trimis cu succes!')
    except Exception as e:
        print(f'Eroare email: {e}')

@app.route('/')
def acasa():
    return render_template('acasa.html')

@app.route('/programare')
def programare():
    return render_template('programare.html')

@app.route('/ore-ocupate')
def ore_ocupate():
    data = request.args.get('data')
    if not data:
        return jsonify({'ore': []})
    programari = Programare.query.filter_by(data=data).all()
    ore = [p.ora for p in programari]
    return jsonify({'ore': ore})

@app.route('/salveaza', methods=['POST'])
def salveaza():
    nume = request.form['nume']
    telefon = request.form['telefon']
    serviciu = request.form['serviciu']
    data = request.form['data']
    ora = request.form['ora']
    email_client = request.form.get('email', '')

    programare_noua = Programare(
        nume=nume,
        telefon=telefon,
        serviciu=serviciu,
        data=data,
        ora=ora
    )
    db.session.add(programare_noua)
    db.session.commit()

    if email_client:
        trimite_email(email_client, nume, serviciu, data, ora)

    return redirect(url_for('confirmare'))

@app.route('/confirmare')
def confirmare():
    return render_template('confirmare.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        admin = Admin.query.filter_by(username=username).first()
        if admin and check_password_hash(admin.password, password):
            login_user(admin)
            return redirect(url_for('admin'))
        flash('Username sau parolă greșită!')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('acasa'))

@app.route('/sterge/<int:id>')
@login_required
def sterge(id):
    programare = db.session.get(Programare, id)
    if programare:
        db.session.delete(programare)
        db.session.commit()
    return redirect(url_for('admin'))

@app.route('/export-excel')
@login_required
def export_excel():
    programari = Programare.query.order_by(Programare.data).all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Programari'

    headers = ['#', 'Nume', 'Telefon', 'Serviciu', 'Data', 'Ora']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(start_color='E91E8C', end_color='E91E8C', fill_type='solid')
        cell.alignment = Alignment(horizontal='center')

    for row, p in enumerate(programari, 2):
        ws.cell(row=row, column=1, value=p.id)
        ws.cell(row=row, column=2, value=p.nume)
        ws.cell(row=row, column=3, value=p.telefon)
        ws.cell(row=row, column=4, value=p.serviciu)
        ws.cell(row=row, column=5, value=p.data)
        ws.cell(row=row, column=6, value=p.ora)

    ws.column_dimensions['A'].width = 5
    ws.column_dimensions['B'].width = 20
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 25
    ws.column_dimensions['E'].width = 15
    ws.column_dimensions['F'].width = 10

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='programari_salon.xlsx'
    )

@app.route('/schimba-parola', methods=['GET', 'POST'])
@login_required
def schimba_parola():
    if request.method == 'POST':
        parola_veche = request.form['parola_veche']
        parola_noua = request.form['parola_noua']
        parola_confirmare = request.form['parola_confirmare']

        if not check_password_hash(current_user.password, parola_veche):
            flash('Parola veche este greșită!')
        elif parola_noua != parola_confirmare:
            flash('Parolele noi nu coincid!')
        elif len(parola_noua) < 6:
            flash('Parola nouă trebuie să aibă cel puțin 6 caractere!')
        else:
            current_user.password = generate_password_hash(parola_noua)
            db.session.commit()
            flash('Parola a fost schimbată cu succes! ✅')

    return render_template('schimba_parola.html')

@app.route('/admin')
@login_required
def admin():
    toate_programarile = Programare.query.order_by(Programare.data).all()
    return render_template('admin.html', programari=toate_programarile)

with app.app_context():
    db.create_all()
    if not Admin.query.filter_by(username='admin').first():
        admin_user = Admin(
            username='admin',
            password=generate_password_hash('salon1234')
        )
        db.session.add(admin_user)
        db.session.commit()

if __name__ == '__main__':
    app.run(debug=True)
