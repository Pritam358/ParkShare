import os
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from sqlalchemy import func, text
from dotenv import load_dotenv
import os
import math
import random
from functools import wraps

# Load environment variables
load_dotenv()

from models import db, User, ParkingSpot, Booking, TrafficZone

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-key-parkshare-123'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///parkshare.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['GOOGLE_MAPS_API_KEY'] = os.getenv('GOOGLE_MAPS_API_KEY')

db.init_app(app)

login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- ROUTES ---

def haversine_distance(lat1, lon1, lat2, lon2):
    R = 6371  # Earth radius in kilometers
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    c = 2*math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

@app.route('/')
def home():
    # Get Search Parameters
    lat_param = request.args.get('lat')
    lng_param = request.args.get('lng')
    query_location = request.args.get('location', '')
    
    spots = ParkingSpot.query.all()
    traffic_alert = None
    
    # 1. Distance Calculation Logic
    if lat_param and lng_param:
        try:
            user_lat = float(lat_param)
            user_lon = float(lng_param)
            
            # Calculate distance for each spot
            # Calculate distance and dynamic availability for each spot
            today = datetime.utcnow()
            for spot in spots:
                # Availability Logic: Total - Active Bookings
                active_bookings = Booking.query.filter(
                    Booking.spot_id == spot.id,
                    Booking.status == 'confirmed',
                    Booking.end_time > today
                ).count()
                
                # We update the *object instance* (not DB commit) to show live data
                spot.available_slots = max(0, spot.total_slots - active_bookings)

                if spot.latitude and spot.longitude:
                    # Add a temporary attribute 'distance' to the object instance
                    spot.distance = haversine_distance(user_lat, user_lon, spot.latitude, spot.longitude)
                else:
                    spot.distance = float('inf') # Push to end if no coords
            
            # Sort spots by distance
            spots.sort(key=lambda x: x.distance)
            
        except ValueError:
            pass # Invalid coords, ignore
    else:
        # If no coords but text query, try simple filter (Legacy behavior)
        if query_location:
            spots = ParkingSpot.query.filter(ParkingSpot.location.ilike(f'%{query_location}%')).all()

    # 2. Traffic Logic
    if query_location:
         zone = TrafficZone.query.filter(TrafficZone.area_name.ilike(f'%{query_location}%')).first()
         if zone and zone.is_full:
             traffic_alert = f"Public parking in {zone.area_name} is full / blocked. Showing private spots."

    # 3. Serialization for Google Map
    spots_data = []
    for spot in spots:
        distance_str = f"{spot.distance:.1f} km" if hasattr(spot, 'distance') and spot.distance != float('inf') else ""
        
        spots_data.append({
            'id': spot.id,
            'title': spot.title,
            'rate': spot.rate,
            'lat': spot.latitude,
            'lng': spot.longitude,
            'type': spot.spot_type,
            'available': spot.available_slots,
            'distance': distance_str
        })

    return render_template('home.html', 
                           spots=spots, 
                           spots_data=spots_data, 
                           google_maps_api_key=app.config['GOOGLE_MAPS_API_KEY'])

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            login_user(user)
            
            # STRICT ROLE REDIRECTION
            if user.email == 'hostdemo@gmail.com' or user.role == 'host':
                return redirect(url_for('host_panel'))
            else:
                return redirect(url_for('dashboard'))
                
        flash('Invalid email or password', 'error')
    return render_template('login.html')

# Middleware to protect Host Routes
def host_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
             return redirect(url_for('login'))
        if current_user.role != 'host':
            flash("Unauthorized access to Host Panel", "error")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        name = f"{first_name} {last_name}".strip()
        
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        # New UI doesn't have role selector, default to driver.
        # In a real app, we might check a hidden field or URL param.
        # role = request.form.get('role', 'driver') # Original line
        
        if password != confirm_password:
            flash('Passwords do not match')
            return redirect(url_for('register'))
        
        # Prevent creating extra host accounts
        role = 'driver' # FORCE DEFAULT
        if email == 'hostdemo@gmail.com':
             role = 'host' # Only specific email gets host role
        
        if User.query.filter_by(email=email).first():
            flash('Email already exists', 'error')
            return redirect(url_for('register'))
            
        new_user = User(name=name, email=email, role=role)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        
        login_user(new_user)
        if role == 'host':
            return redirect(url_for('host_panel'))
        return redirect(url_for('dashboard'))
        
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html')

@app.route('/dashboard')
@login_required
def dashboard():
    # STRICT SEPARATION: Hosts cannot access User Dashboard
    if current_user.role == 'host':
        return redirect(url_for('host_panel'))

    # Unified Dashboard (Driver/User View)
    # Everyone sees their booking activity here.
    # Hosts can access their Host Panel via a link.
    
    my_bookings = Booking.query.filter_by(user_id=current_user.id).all()
    
    # Filter for active bookings
    active = [b for b in my_bookings if b.status == 'confirmed' and b.end_time > datetime.utcnow()]
    
    # Past/Completed bookings
    past = [b for b in my_bookings if b.status in ['completed', 'cancelled'] or (b.status == 'confirmed' and b.end_time < datetime.utcnow())]
    
    # Total Spent logic
    total_spent = sum((b.total_amount + 10) for b in my_bookings if b.status in ['confirmed', 'completed'])
    
    stats = {
        'active_bookings': len(active),
        'completed_bookings': len(past),
        'total_spent': total_spent
    }
    
    return render_template('dashboard.html', stats=stats, active_bookings=active, past_bookings=past, google_maps_api_key=app.config['GOOGLE_MAPS_API_KEY'])

@app.route('/host/add-parking', methods=['GET', 'POST'])
@login_required
def add_parking():
    if current_user.role != 'host':
        flash('Unauthorized')
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        title = request.form.get('title')
        location = request.form.get('location') # This acts as a manual address string
        rate = float(request.form.get('rate'))
        total_slots = int(request.form.get('total_slots'))
        spot_type = request.form.get('spot_type')
        description = request.form.get('description')
        
        # Geo-fields
        lat = request.form.get('lat')
        lng = request.form.get('lng')
        address_from_map = request.form.get('map_address') # Explicit map address if available
        
        # Use map address if provided and location is empty or just generic, 
        # but usually we want to keep what user typed or replace it. 
        # Let's save both or prefer one.
        final_location = location
        if address_from_map:
            final_location = address_from_map
            
        new_spot = ParkingSpot(
            host_id=current_user.id,
            title=title,
            location=final_location,
            rate=rate,
            total_slots=total_slots,
            available_slots=total_slots, # Initially all available
            spot_type=spot_type,
            description=description,
            image_url='https://images.unsplash.com/photo-1590674899505-1c5c41951f89?q=80&w=1600', # Default placeholder
            latitude=float(lat) if lat else None,
            longitude=float(lng) if lng else None,
            address=address_from_map
        )
        db.session.add(new_spot)
        db.session.commit()
        flash('Parking spot added successfully!')
        return redirect(url_for('dashboard'))
        
    return render_template('add_parking.html', google_maps_api_key=app.config['GOOGLE_MAPS_API_KEY'])

@app.route('/spot/<int:spot_id>')
def spot_details(spot_id):
    spot = ParkingSpot.query.get_or_404(spot_id)
    return render_template('details.html', spot=spot)

@app.route('/booking/confirm/<int:spot_id>', methods=['GET'])
@login_required
def confirm_booking(spot_id):
    spot = ParkingSpot.query.get_or_404(spot_id)
    date_str = request.args.get('date')
    start_str = request.args.get('start_time')
    end_str = request.args.get('end_time')
    
    # Calculate duration and cost
    fmt = '%H:%M'
    try:
        t1 = datetime.strptime(start_str, fmt)
        t2 = datetime.strptime(end_str, fmt)
        duration_hours = (t2 - t1).seconds / 3600
        if duration_hours <= 0:
            duration_hours = 0
    except:
        duration_hours = 0
        
    total_amount = round(duration_hours * spot.rate, 2)
    
    return render_template('checkout.html', 
                           spot=spot, 
                           date=date_str, 
                           start_time=start_str, 
                           end_time=end_str, 
                           duration=round(duration_hours, 1),
                           total_amount=total_amount)

@app.route('/booking/process', methods=['POST'])
@login_required
def process_payment():
    spot_id = request.form.get('spot_id')
    date_str = request.form.get('date')
    start_time_str = request.form.get('start_time') # HH:MM
    end_time_str = request.form.get('end_time') # HH:MM
    amount = float(request.form.get('total_amount'))
    
    # Construct datetime objects
    # This is simplified; in production, handle dates more robustly
    start_dt_str = f"{date_str} {start_time_str}"
    end_dt_str = f"{date_str} {end_time_str}"
    start_dt = datetime.strptime(start_dt_str, '%Y-%m-%d %H:%M')
    end_dt = datetime.strptime(end_dt_str, '%Y-%m-%d %H:%M')
    
    # Check availability (Prevent Double Booking)
    spot = ParkingSpot.query.get(spot_id)
    # Ideally checking overlapping bookings count vs available_slots
    # Booking Overlap: (StartA <= EndB) and (EndA >= StartB)
    overlapping = Booking.query.filter(
        Booking.spot_id == spot_id,
        Booking.start_time < end_dt,
        Booking.end_time > start_dt,
        Booking.status == 'confirmed'
    ).count()
    
    if overlapping >= spot.total_slots:
        flash('Sorry, this spot is fully booked for the selected time.')
        return redirect(url_for('spot_details', spot_id=spot_id))

    # Duplicate Booking Check (User Level)
    existing_booking = Booking.query.filter_by(
        user_id=current_user.id,
        spot_id=spot_id,
        start_time=start_dt
    ).first()
    
    if existing_booking:
        flash('You have already booked this spot for this time.')
        return redirect(url_for('dashboard'))
    
    # Create Booking
    new_booking = Booking(
        user_id=current_user.id,
        spot_id=spot_id,
        start_time=start_dt,
        end_time=end_dt,
        total_amount=amount
    )
    
    # Update spot availability logic is complex (it changes over time), 
    # for this demo we decrement if it's currently active, 
    # but simplest is just trusting the Capacity Check above.
    # We won't permanently decrement 'available_slots' column unless it's a persistent change, 
    # usually availability is calculated dynamically.
    # But let's decrement it for the visual effect if the user wants "Updates slot availability immediately"
    # Simplified: If valid booking, reduce count. (Resetting is a background task).
    if spot.available_slots > 0:
        spot.available_slots -= 1
        
    db.session.add(new_booking)
    db.session.commit()
    
    flash('Booking Confirmed Successfully!')
    return redirect(url_for('dashboard'))

@app.route('/host/panel')
@login_required
def host_panel():
    # 1. Calculate Total Earnings (Sum of all bookings for this host's spots)
    # Join Booking with ParkingSpot to filter by host_id
    earnings = db.session.query(func.sum(Booking.total_amount))\
        .join(ParkingSpot)\
        .filter(ParkingSpot.host_id == current_user.id, Booking.status != 'cancelled')\
        .scalar() or 0.0

    # 2. Count Active Bookings (confirmed and end_time > now)
    now = datetime.utcnow()
    active_bookings_count = db.session.query(Booking)\
        .join(ParkingSpot)\
        .filter(ParkingSpot.host_id == current_user.id, Booking.status == 'confirmed', Booking.end_time > now)\
        .count()

    # 3. Calculate Occupancy Rate
    # Total capacity of all host's spots
    total_capacity = db.session.query(func.sum(ParkingSpot.total_slots))\
        .filter(ParkingSpot.host_id == current_user.id)\
        .scalar() or 0
    
    occupancy_rate = 0
    if total_capacity > 0:
        occupancy_rate = round((active_bookings_count / total_capacity) * 100)

    # 4. Recent Activity (Latest 5 bookings)
    recent_activity = db.session.query(Booking)\
        .join(ParkingSpot)\
        .filter(ParkingSpot.host_id == current_user.id)\
        .order_by(Booking.created_at.desc())\
        .limit(5)\
        .all()

    # 5. Calculate Daily Revenue for Chart (Last 10 Days)
    revenue_dates = []
    revenue_values = []
    
    # We use 'today' based on server time, usually UTC in this context
    today = datetime.utcnow().date()
    
    for i in range(9, -1, -1):
        target_date = today - timedelta(days=i)
        date_label = target_date.strftime('%d %b') # e.g. "28 Jan"
        
        # Sum payments for bookings created on this specific day
        daily_sum = db.session.query(func.sum(Booking.total_amount))\
            .join(ParkingSpot)\
            .filter(ParkingSpot.host_id == current_user.id, 
                    func.date(Booking.created_at) == target_date,
                    Booking.status != 'cancelled')\
            .scalar() or 0.0
            
        revenue_dates.append(date_label)
        revenue_values.append(float(daily_sum))

    return render_template('host/dashboard.html', 
                           earnings=earnings, 
                           active_bookings=active_bookings_count,
                           occupancy_rate=occupancy_rate,
                           recent_activity=recent_activity,
                           revenue_dates=revenue_dates,
                           revenue_values=revenue_values,
                           user=current_user)

@app.route('/host/listings')
@login_required
def host_listings():
    spots = ParkingSpot.query.filter_by(host_id=current_user.id).all()
    return render_template('host/listings.html', spots=spots, user=current_user)

@app.route('/host/reservations')
@login_required
def host_reservations():
    # Fetch bookings for all spots owned by current_user
    bookings = db.session.query(Booking)\
        .join(ParkingSpot)\
        .filter(ParkingSpot.host_id == current_user.id)\
        .order_by(Booking.start_time.desc())\
        .all()
    return render_template('host/reservations.html', bookings=bookings, user=current_user)

@app.route('/host/todo')
@login_required
def host_todo():
    tasks = []
    
    # Generate tasks from Upcoming Bookings
    upcoming_bookings = Booking.query.join(ParkingSpot).filter(
        ParkingSpot.host_id == current_user.id,
        Booking.status == 'confirmed',
        Booking.start_time > datetime.utcnow()
    ).order_by(Booking.start_time.asc()).limit(3).all()

    for booking in upcoming_bookings:
        tasks.append({
            'text': f"Prepare {booking.spot.title} for upcoming reservation by {booking.user.name}",
            'completed': False,
            'category': 'Upcoming'
        })

    # Generate tasks from Recent Completed Bookings (Follow-up)
    recent_completed = Booking.query.join(ParkingSpot).filter(
        ParkingSpot.host_id == current_user.id,
        Booking.status == 'completed'
    ).order_by(Booking.end_time.desc()).limit(2).all()

    for booking in recent_completed:
        tasks.append({
            'text': f"Review reservation #{booking.id} completed by {booking.user.name}",
            'completed': False,
            'category': 'Review'
        })

    # Generate General Spot Checks
    spots = ParkingSpot.query.filter_by(host_id=current_user.id).all()
    for spot in spots:
        if spot.available_slots <= 1:
             tasks.append({
                'text': f"Check availability for {spot.title} (Low slots)",
                'completed': False,
                'category': 'Maintenance'
            })
        if random.choice([True, False]): # Random maintenance task for realism
            tasks.append({
                'text': f"Routine safety check for {spot.title}",
                'completed': False,
                'category': 'Maintenance'
            })

    # Add a completed task for demo
    tasks.append({
        'text': "Verify bank account details for payouts",
        'completed': True,
        'category': 'Admin'
    })
    
    # Calculate progress
    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t['completed'])
    progress = int((completed_tasks / total_tasks * 100)) if total_tasks > 0 else 0

    return render_template('host/todo.html', user=current_user, tasks=tasks, progress=progress, completed_count=completed_tasks, total_count=total_tasks)

@app.route('/host/earnings')
@login_required
def host_earnings():
    # Calculate Total Earnings
    earnings = db.session.query(func.sum(Booking.total_amount))\
        .join(ParkingSpot)\
        .filter(ParkingSpot.host_id == current_user.id, Booking.status != 'cancelled')\
        .scalar() or 0.0

    # Fetch recent transactions (bookings)
    transactions = db.session.query(Booking)\
        .join(ParkingSpot)\
        .filter(ParkingSpot.host_id == current_user.id)\
        .order_by(Booking.created_at.desc())\
        .limit(20)\
        .all()
        
    return render_template('host/earnings.html', earnings=earnings, transactions=transactions, user=current_user)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Migration: Add new columns if they don't exist (basic check)
        inspector = db.inspect(db.engine)
        columns = [c['name'] for c in inspector.get_columns('parking_spots')]
        if 'latitude' not in columns:
            print("Migrating: Adding latitude column")
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE parking_spots ADD COLUMN latitude FLOAT'))
        if 'longitude' not in columns:
            print("Migrating: Adding longitude column")
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE parking_spots ADD COLUMN longitude FLOAT'))
        if 'address' not in columns:
            print("Migrating: Adding address column")
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE parking_spots ADD COLUMN address TEXT'))
        
        # Seed traffic zones if empty
        if not TrafficZone.query.first():
            db.session.add(TrafficZone(area_name="Downtown", is_full=True, traffic_status="Blocked"))
            db.session.add(TrafficZone(area_name="Tech City", is_full=False, traffic_status="Normal"))
            db.session.commit()
    app.run(debug=True, port=5000)
