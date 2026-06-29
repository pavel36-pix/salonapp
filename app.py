from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_babel import Babel, _
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
import io
from datetime import datetime, timedelta

app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///salon.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['BABEL_DEFAULT_LOCALE'] = 'ro'
app.config['BABEL_SUPPORTED_LOCALES'] = ['ro', 'en']
app.secret_key = 'salonapp_secret'

db = SQLAlchemy(app)
babel = Babel(app)
login_manager = LoginManager(app)
login_manager.login_view = 'superadmin_login'

def get_locale():
    return request.accept_languages.best_match(['ro', 'en'])

babel.init_app(app, locale_selector=get_locale)

class Salon(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nume = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    data_creare = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='trial')
    programari = db.relationship('Programare', backref='salon', lazy=True)

    def status_curent(self):
        if self.status == 'blocat':
            return 'blocat'
        if self.status == 'activ':
            return 'activ'
        zile_trecute = (datetime.utcnow() - self.data_creare).days
        if zile_trecute >= 7:
            return 'expirat'
        return 'trial'

    def zile_ramase_trial(self):
        zile_trecute = (datetime.utcnow() - self.data_creare).days
        ramase = 7 - zile_trecute
        return max(0, ramase)

    def acces_permis(self):
        status = self.status_curent()
        return status in ['trial', 'activ']

class Admin(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    salon_id = db.Column(db.Integer, db.ForeignKey('salon.id'), nullable=True)

class Programare(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nume = db.Column(db.String(100), nullable=False)
    telefon = db.Column(db.String(20), nullable=False)
    serviciu = db.Column(db.String(100), nullable=False)
    data = db.Column(db.String(50), nullable=False)
    ora = db.Column(db.String(10), nullable=False)
    salon_id = db.Column(db.Integer, db.ForeignKey('salon.id'), nullable=True)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Admin, int(user_id))

@app.route('/')
def acasa():
    return render_template('acasa.html')

@app.route('/salon/<slug>')
def salon_programare(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    if not salon.acces_permis():
        return render_template('blocat.html', salon=salon)
    return render_template('programare.html', salon=salon)

@app.route('/salon/<slug>/ore-ocupate')
def ore_ocupate(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    data = request.args.get('data')
    if not data:
        return jsonify({'ore': []})
    programari = Programare.query.filter_by(salon_id=salon.id, data=data).all()
    ore = [p.ora for p in programari]
    return jsonify({'ore': ore})

@app.route('/salon/<slug>/salveaza', methods=['POST'])
def salveaza(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    if not salon.acces_permis():
        return render_template('blocat.html', salon=salon)
    programare_noua = Programare(
        nume=request.form['nume'],
        telefon=request.form['telefon'],
        serviciu=request.form['serviciu'],
        data=request.form['data'],
        ora=request.form['ora'],
        salon_id=salon.id
    )
    db.session.add(programare_noua)
    db.session.commit()
    return redirect(url_for('confirmare', slug=slug))

@app.route('/salon/<slug>/confirmare')
def confirmare(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    return render_template('confirmare.html', salon=salon)

@app.route('/salon/<slug>/login', methods=['GET', 'POST'])
def salon_login(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        admin = Admin.query.filter_by(username=username, salon_id=salon.id).first()
        if admin and check_password_hash(admin.password, password):
            login_user(admin)
            return redirect(url_for('salon_admin', slug=slug))
        flash('Username sau parolă greșită!')
    return render_template('login.html', salon=salon)

@app.route('/salon/<slug>/admin')
@login_required
def salon_admin(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    if current_user.salon_id != salon.id:
        return redirect(url_for('salon_login', slug=slug))
    if not salon.acces_permis():
        return render_template('blocat.html', salon=salon)
    programari = Programare.query.filter_by(salon_id=salon.id).order_by(Programare.data).all()
    return render_template('admin.html', programari=programari, salon=salon)

@app.route('/salon/<slug>/programare-noua', methods=['GET', 'POST'])
@login_required
def programare_noua(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    if current_user.salon_id != salon.id:
        return redirect(url_for('salon_login', slug=slug))
    if not salon.acces_permis():
        return render_template('blocat.html', salon=salon)

    if request.method == 'POST':
        programare = Programare(
            nume=request.form['nume'],
            telefon=request.form['telefon'],
            serviciu=request.form['serviciu'],
            data=request.form['data'],
            ora=request.form['ora'],
            salon_id=salon.id
        )
        db.session.add(programare)
        db.session.commit()
        flash('Programare adăugată cu succes! ✅')
        return redirect(url_for('salon_admin', slug=slug))

    return render_template('programare_admin.html', salon=salon)

@app.route('/salon/<slug>/sterge/<int:id>')
@login_required
def sterge(slug, id):
    programare = db.session.get(Programare, id)
    if programare:
        db.session.delete(programare)
        db.session.commit()
    return redirect(url_for('salon_admin', slug=slug))

@app.route('/salon/<slug>/export-excel')
@login_required
def export_excel(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
    programari = Programare.query.filter_by(salon_id=salon.id).order_by(Programare.data).all()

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
        download_name=f'programari_{slug}.xlsx'
    )

@app.route('/salon/<slug>/schimba-parola', methods=['GET', 'POST'])
@login_required
def schimba_parola(slug):
    salon = Salon.query.filter_by(slug=slug).first_or_404()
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
    return render_template('schimba_parola.html', salon=salon)

@app.route('/superadmin/login', methods=['GET', 'POST'])
def superadmin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        admin = Admin.query.filter_by(username=username, salon_id=None).first()
        if admin and check_password_hash(admin.password, password):
            login_user(admin)
            return redirect(url_for('superadmin'))
        flash('Username sau parolă greșită!')
    return render_template('superadmin_login.html')

@app.route('/superadmin')
@login_required
def superadmin():
    if current_user.salon_id is not None:
        return redirect(url_for('acasa'))
    saloane = Salon.query.all()
    return render_template('superadmin.html', saloane=saloane)

@app.route('/superadmin/adauga-salon', methods=['POST'])
@login_required
def adauga_salon():
    if current_user.salon_id is not None:
        return redirect(url_for('acasa'))

    nume = request.form['nume']
    slug = request.form['slug']
    username = request.form['username']
    password = request.form['password']

    # Verificare slug duplicat
    if Salon.query.filter_by(slug=slug).first():
        flash(f'❌ Slug-ul "{slug}" există deja! Alege un alt slug.')
        return redirect(url_for('superadmin'))

    # Verificare username duplicat
    if Admin.query.filter_by(username=username).first():
        flash(f'❌ Username-ul "{username}" există deja! Alege alt username.')
        return redirect(url_for('superadmin'))

    salon_nou = Salon(
        nume=nume,
        slug=slug,
        password=generate_password_hash(password),
        data_creare=datetime.utcnow(),
        status='trial'
    )
    db.session.add(salon_nou)
    db.session.flush()

    admin_nou = Admin(
        username=username,
        password=generate_password_hash(password),
        salon_id=salon_nou.id
    )
    db.session.add(admin_nou)
    db.session.commit()

    flash(f'✅ Salonul {nume} a fost adăugat cu succes! (Trial 7 zile)')
    return redirect(url_for('superadmin'))

@app.route('/superadmin/activeaza/<int:id>')
@login_required
def activeaza_salon(id):
    if current_user.salon_id is not None:
        return redirect(url_for('acasa'))
    salon = db.session.get(Salon, id)
    if salon:
        salon.status = 'activ'
        db.session.commit()
        flash(f'✅ Salonul {salon.nume} a fost activat!')
    return redirect(url_for('superadmin'))

@app.route('/superadmin/blocheaza/<int:id>')
@login_required
def blocheaza_salon(id):
    if current_user.salon_id is not None:
        return redirect(url_for('acasa'))
    salon = db.session.get(Salon, id)
    if salon:
        salon.status = 'blocat'
        db.session.commit()
        flash(f'🔒 Salonul {salon.nume} a fost blocat!')
    return redirect(url_for('superadmin'))

@app.route('/superadmin/sterge-salon/<int:id>')
@login_required
def sterge_salon(id):
    if current_user.salon_id is not None:
        return redirect(url_for('acasa'))
    salon = db.session.get(Salon, id)
    if salon:
        Programare.query.filter_by(salon_id=id).delete()
        Admin.query.filter_by(salon_id=id).delete()
        db.session.delete(salon)
        db.session.commit()
        flash('✅ Salonul a fost șters!')
    return redirect(url_for('superadmin'))

@app.route('/logout')
@login_required
def logout():
    salon_id = current_user.salon_id
    logout_user()
    if salon_id is not None:
        salon = db.session.get(Salon, salon_id)
        if salon:
            return redirect(url_for('salon_login', slug=salon.slug))
    return redirect(url_for('superadmin_login'))

with app.app_context():
    db.create_all()
    if not Admin.query.filter_by(username='superadmin').first():
        superadmin_user = Admin(
            username='superadmin',
            password=generate_password_hash('super1234'),
            salon_id=None
        )
        db.session.add(superadmin_user)
        db.session.commit()
        print("Superadmin creat: user=superadmin, parola=super1234")

if __name__ == '__main__':
    app.run(debug=True)
