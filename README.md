# ParkShare - Community Parking & Traffic Routing System

This is the Phase 4 execution of the ParkShare project, implementing a full Python Flask backend and SQLite database to power the provided frontend templates.

## 🚀 Features implemented
- **User Authentication**: Register and Login for Drivers and Hosts.
- **Role-Based Dashboard**:
  - **Hosts**: Add parking spots, view specific listings and earnings.
  - **Drivers**: Search parking, view traffic status, book spots, and view history.
- **Smart Search & Traffic Logic**:
  - Searches parking spots by location (e.g., "Downtown").
  - Checks Traffic Zones: If "Public Parking" is marked as full in the database, the system alerts the driver and suggests private spots.
- **Booking System**:
  - Prevents double booking for the same time slot.
  - Updates spot availability simulated on successful booking.
  - Calculates cost based on duration.

## 🛠️ Tech Stack
- **Backend**: Python (Flask)
- **Database**: SQLite (via SQLAlchemy)
- **Templating**: Jinja2 (Using provided HTML designs)
- **Styling**: Embedded CSS (as provided)

## 📂 Project Structure
```
/
├── app.py              # Main application entry point
├── models.py           # Database models (User, ParkingSpot, Booking, TrafficZone)
├── requirements.txt    # Python dependencies
├── templates/          # HTML Templates adapted to Jinja2
│   ├── login.html
│   ├── register.html
│   ├── home.html       # Search & Traffic status
│   ├── dashboard.html  # Role-specific dashboard
│   ├── details.html    # Booking form
│   ├── checkout.html   # Payment simulation
│   └── add_parking.html # Host add spot form
└── instance/           # Database file location (created on run)
```

## ⚙️ Setup & Run Instructions

1.  **Configure API Keys**:
    *   **Create a Google Cloud Project**: Go to the [Google Cloud Console](https://console.cloud.google.com/).
    *   **Enable APIs**: Enable **Maps JavaScript API**, **Places API**, and **Geocoding API**.
    *   **Create Credentials**: Go to "Credentials" > "Create Credentials" > "API Key".
    *   **Restrict Key (Recommended)**: Restrict the key to `HTTP referrers` (e.g., `localhost`) and specific APIs to prevent unauthorized use.
    *   **Env Setup**: Create a `.env` file in the project root and add:
        ```
        GOOGLE_MAPS_API_KEY=your_generated_api_key_here
        ```

2.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

3.  **Run the Application**:
    ```bash
    python app.py
    ```
    *   *Database Migration*: On first run, new columns (latitude, longitude, address) will be automatically added to the SQLite database.
    *   *Seeding*: The app seeds traffic zones if empty.

4.  **Access the App**:
    Open [http://localhost:5000](http://localhost:5000) in your browser.

## 🗺️ Google Maps Integration (Phase 4)
- **Host Location Pinning**: Hosts can click on the embedded map in "Add Parking" to automatically capture latitude, longitude, and address (via Geocoding).
- **Driver Search Map**: The Home page displays markers for all available spots.
- **Smart Distance Logic**: The backend implements the Haversine formula to calculate distances between coordinates (ready for advanced sorting logic).
- **Security**: API keys are loaded via environment variables to prevent exposure in source code.
