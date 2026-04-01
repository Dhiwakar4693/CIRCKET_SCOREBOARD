from flask import Flask, render_template, request, jsonify, redirect, url_for
import uuid
import sqlite3
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = 'cricket_scorer_secret_key_2026'

# Database setup
DATABASE = 'cricket_matches.db'

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize the database with tables"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Create matches table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS matches (
            match_id TEXT PRIMARY KEY,
            host_team TEXT NOT NULL,
            visitor_team TEXT NOT NULL,
            first_innings_runs INTEGER DEFAULT 0,
            first_innings_wickets INTEGER DEFAULT 0,
            first_innings_overs TEXT DEFAULT '0.0',
            second_innings_runs INTEGER DEFAULT 0,
            second_innings_wickets INTEGER DEFAULT 0,
            second_innings_overs TEXT DEFAULT '0.0',
            target INTEGER DEFAULT NULL,
            winner TEXT,
            result TEXT,
            match_date TEXT,
            status TEXT DEFAULT 'ongoing'
        )
    ''')
    
    # Create players table for batting stats
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS batting_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id TEXT,
            innings INTEGER,
            player_name TEXT,
            runs INTEGER,
            balls INTEGER,
            fours INTEGER,
            sixes INTEGER,
            out_description TEXT,
            FOREIGN KEY (match_id) REFERENCES matches(match_id)
        )
    ''')
    
    # Create players table for bowling stats
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bowling_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id TEXT,
            innings INTEGER,
            player_name TEXT,
            overs REAL,
            maidens INTEGER,
            runs INTEGER,
            wickets INTEGER,
            FOREIGN KEY (match_id) REFERENCES matches(match_id)
        )
    ''')
    
    conn.commit()
    conn.close()
    print("Database initialized successfully!")

# Initialize database when app starts
init_db()

# Store active matches in memory
active_matches = {}


class CricketMatch:
    def __init__(self):
        self.match_id = str(uuid.uuid4())[:8]
        self.host_team = ""
        self.visitor_team = ""
        self.overs_limit = 16
        self.current_innings = 1
        self.batting_team = ""
        self.bowling_team = ""

        # Batsmen
        self.striker = {"name": "", "runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False}
        self.non_striker = {"name": "", "runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False}
        self.batsmen_list = []

        # Bowler
        self.current_bowler = {"name": "", "overs": 0, "maidens": 0, "runs": 0, "wickets": 0, "balls": 0}
        self.current_over_balls = []
        self.bowlers_used = []

        # Match stats
        self.total_runs = 0
        self.total_wickets = 0
        self.total_balls = 0
        self.extras = {"wide": 0, "no_ball": 0, "byes": 0, "leg_byes": 0}
        self.ball_history = []
        self.partnership_runs = 0
        self.partnership_balls = 0

        # Flags
        self.match_started = False
        self.match_ended = False
        self.innings_ended = False
        self.target = None
        self.waiting_for_next_bowler = False
        self.waiting_for_new_batsman = False
        self.waiting_for_wicket_type = False
        self.waiting_for_second_innings_setup = False
        self.fallen_wicket_batsman = None

        # First innings snapshot
        self.first_innings_runs = 0
        self.first_innings_wickets = 0
        self.first_innings_overs = "0.0"
        self.first_innings_batsmen = []
        self.first_innings_bowlers = []
        self.first_innings_extras = {"wide": 0, "no_ball": 0, "byes": 0, "leg_byes": 0}

        # Current stats for scoreboard
        self.current_batsmen = []
        self.current_bowlers = []

    def update_current_stats(self):
        """Update the current_batsmen and current_bowlers lists."""
        # Batsmen
        current_batsmen = []
        if self.striker and self.striker.get('name') and self.striker['name']:
            sr = (self.striker['runs'] / self.striker['balls'] * 100) if self.striker['balls'] > 0 else 0
            current_batsmen.append({
                'name': self.striker['name'],
                'runs': self.striker['runs'],
                'balls': self.striker['balls'],
                'fours': self.striker['fours'],
                'sixes': self.striker['sixes'],
                'sr': round(sr, 2),
                'is_striker': True,
                'is_out': False
            })
        if self.non_striker and self.non_striker.get('name') and self.non_striker['name']:
            sr = (self.non_striker['runs'] / self.non_striker['balls'] * 100) if self.non_striker['balls'] > 0 else 0
            current_batsmen.append({
                'name': self.non_striker['name'],
                'runs': self.non_striker['runs'],
                'balls': self.non_striker['balls'],
                'fours': self.non_striker['fours'],
                'sixes': self.non_striker['sixes'],
                'sr': round(sr, 2),
                'is_striker': False,
                'is_out': False
            })
        for b in self.batsmen_list:
            if b.get('name') and b['name']:
                sr = (b['runs'] / b['balls'] * 100) if b['balls'] > 0 else 0
                current_batsmen.append({
                    'name': b['name'],
                    'runs': b['runs'],
                    'balls': b['balls'],
                    'fours': b['fours'],
                    'sixes': b['sixes'],
                    'sr': round(sr, 2),
                    'is_striker': False,
                    'is_out': True
                })
        self.current_batsmen = current_batsmen

        # Bowlers
        bowler_stats = {}
        for ball in self.ball_history:
            bowler = ball.get('bowler')
            if bowler and bowler != '-':
                if bowler not in bowler_stats:
                    bowler_stats[bowler] = {'overs': 0, 'runs': 0, 'wickets': 0, 'balls': 0}
                if ball.get('wicket'):
                    bowler_stats[bowler]['wickets'] += 1
                runs = ball.get('runs', 0) + ball.get('extra_runs', 0)
                bowler_stats[bowler]['runs'] += runs
                if ball.get('counts_as_ball', True):
                    bowler_stats[bowler]['balls'] += 1
                    bowler_stats[bowler]['overs'] = bowler_stats[bowler]['balls'] / 6
        current_bowlers = []
        for name, stats in bowler_stats.items():
            economy = (stats['runs'] / stats['overs']) if stats['overs'] > 0 else 0
            current_bowlers.append({
                'name': name,
                'overs': round(stats['overs'], 1),
                'maidens': 0,
                'runs': stats['runs'],
                'wickets': stats['wickets'],
                'economy': round(economy, 2)
            })
        self.current_bowlers = current_bowlers

    # ---- Core scoring methods ----
    def add_runs(self, runs):
        if self.match_ended or self.innings_ended:
            return {"error": "Match or innings has ended"}
        if self.waiting_for_second_innings_setup:
            return {"error": "First innings completed", "innings_completed": True}
        if self.waiting_for_next_bowler:
            return {"error": "Please select next bowler first", "waiting_for_bowler": True}
        if self.waiting_for_new_batsman:
            return {"error": "Please select new batsman first", "waiting_for_batsman": True}
        if self.waiting_for_wicket_type:
            return {"error": "Please select wicket type first", "waiting_for_wicket_type": True}

        self.striker["runs"] += runs
        self.striker["balls"] += 1
        if runs == 4:
            self.striker["fours"] += 1
        elif runs == 6:
            self.striker["sixes"] += 1

        self.total_runs += runs
        self.partnership_runs += runs
        self.partnership_balls += 1
        self.current_bowler["runs"] += runs
        self.current_bowler["balls"] += 1
        self.total_balls += 1

        ball_record = {
            "ball_number": self.total_balls,
            "runs": runs,
            "wicket": False,
            "extra_type": None,
            "extra_runs": 0,
            "batsman": self.striker["name"],
            "bowler": self.current_bowler["name"],
            "counts_as_ball": True
        }
        self.ball_history.append(ball_record)
        self.current_over_balls.append(ball_record)

        valid_balls = [b for b in self.current_over_balls if b.get('counts_as_ball', True)]
        if len(valid_balls) == 6:
            self.complete_over()

        if runs % 2 == 1:
            self.switch_strike()

        if self.total_balls >= self.overs_limit * 6 or self.total_wickets >= 10:
            self.end_innings()
            return {"success": True, "innings_ended": True}

        if self.current_innings == 2 and self.target and self.total_runs >= self.target:
            self.match_ended = True
            return {"success": True, "match_won": True}

        self.update_current_stats()
        return {"success": True}

    def prepare_wicket(self):
        if self.waiting_for_wicket_type:
            return {"error": "Already waiting for wicket type"}
        if self.waiting_for_new_batsman:
            return {"error": "Please add new batsman first"}
        self.waiting_for_wicket_type = True
        return {"success": True, "waiting_for_wicket_type": True}

    def add_wicket(self, wicket_type, fielder=None, bowler_helper=None):
        if self.match_ended or self.innings_ended:
            return {"error": "Match or innings has ended"}
        if self.waiting_for_next_bowler:
            return {"error": "Please select next bowler first", "waiting_for_bowler": True}
        if self.total_wickets >= 10:
            self.end_innings()
            return {"success": True, "innings_ended": True}

        out_batsman = self.striker.copy()
        self.total_wickets += 1
        self.current_bowler["wickets"] += 1
        self.current_bowler["balls"] += 1
        self.partnership_runs = 0
        self.partnership_balls = 0

        ball_record = {
            "ball_number": self.total_balls + 1,
            "runs": 0,
            "wicket": True,
            "wicket_type": wicket_type,
            "wicket_batsman": out_batsman["name"],
            "bowler": self.current_bowler["name"],
            "fielder": fielder,
            "batsman_runs": out_batsman["runs"],
            "batsman_balls": out_batsman["balls"],
            "counts_as_ball": True
        }
        self.total_balls += 1
        self.ball_history.append(ball_record)
        self.current_over_balls.append(ball_record)
        self.striker["out"] = True
        self.batsmen_list.append(out_batsman)

        valid_balls = [b for b in self.current_over_balls if b.get('counts_as_ball', True)]
        if len(valid_balls) == 6:
            self.complete_over()

        if self.total_wickets >= 10:
            self.end_innings()
            return {"success": True, "innings_ended": True}

        self.striker = None
        self.fallen_wicket_batsman = out_batsman
        self.waiting_for_new_batsman = True
        self.waiting_for_wicket_type = False

        self.update_current_stats()
        return {"success": True, "wicket_taken": True, "out_batsman": out_batsman["name"]}

    def add_new_batsman(self, batsman_name):
        if not self.waiting_for_new_batsman:
            return {"error": "Not waiting for new batsman"}
        self.striker = {
            "name": batsman_name,
            "runs": 0,
            "balls": 0,
            "fours": 0,
            "sixes": 0,
            "out": False
        }
        self.waiting_for_new_batsman = False
        self.fallen_wicket_batsman = None
        self.update_current_stats()
        return {"success": True}

    def add_extra(self, extra_type, runs=0):
        if self.match_ended or self.innings_ended:
            return {"error": "Match or innings has ended"}
        if self.waiting_for_second_innings_setup:
            return {"error": "First innings completed", "innings_completed": True}
        if self.waiting_for_next_bowler:
            return {"error": "Please select next bowler first", "waiting_for_bowler": True}
        if self.waiting_for_new_batsman:
            return {"error": "Please select new batsman first", "waiting_for_batsman": True}
        if self.waiting_for_wicket_type:
            return {"error": "Please select wicket type first", "waiting_for_wicket_type": True}

        if extra_type == "wide":
            self.extras["wide"] += 1
            self.total_runs += 1
            self.current_bowler["runs"] += 1
            ball_record = {
                "ball_number": len(self.ball_history) + 1,
                "runs": 0,
                "wicket": False,
                "extra_type": "wide",
                "extra_runs": 1,
                "batsman": self.striker["name"] if self.striker else "Batsman",
                "bowler": self.current_bowler["name"],
                "counts_as_ball": False
            }
            self.ball_history.append(ball_record)
            self.current_over_balls.append(ball_record)

        elif extra_type == "no_ball":
            self.extras["no_ball"] += 1
            self.total_runs += runs
            self.current_bowler["runs"] += runs
            if runs > 0 and self.striker:
                self.striker["runs"] += runs
                self.striker["balls"] += 1
                if runs == 4:
                    self.striker["fours"] += 1
                elif runs == 6:
                    self.striker["sixes"] += 1
            ball_record = {
                "ball_number": len(self.ball_history) + 1,
                "runs": runs,
                "wicket": False,
                "extra_type": "no_ball",
                "extra_runs": runs,
                "batsman": self.striker["name"] if self.striker else "Batsman",
                "bowler": self.current_bowler["name"],
                "counts_as_ball": False
            }
            self.ball_history.append(ball_record)
            self.current_over_balls.append(ball_record)
            self.current_bowler["balls"] += 1

        else:  # byes, leg_byes
            self.extras[extra_type] += 1
            self.total_runs += 1
            self.current_bowler["runs"] += 1
            self.current_bowler["balls"] += 1
            self.total_balls += 1
            ball_record = {
                "ball_number": self.total_balls,
                "runs": 0,
                "wicket": False,
                "extra_type": extra_type,
                "extra_runs": 1,
                "batsman": self.striker["name"] if self.striker else "Batsman",
                "bowler": self.current_bowler["name"],
                "counts_as_ball": True
            }
            self.ball_history.append(ball_record)
            self.current_over_balls.append(ball_record)

        valid_balls = [b for b in self.current_over_balls if b.get('counts_as_ball', True)]
        if len(valid_balls) == 6:
            self.complete_over()
        if self.total_balls >= self.overs_limit * 6:
            self.end_innings()

        self.update_current_stats()
        return {"success": True}

    def complete_over(self):
        if self.current_bowler:
            self.current_bowler["overs"] = self.current_bowler["balls"] / 6
            if self.current_bowler["name"] not in self.bowlers_used:
                self.bowlers_used.append(self.current_bowler["name"])
            valid_balls = [b for b in self.current_over_balls if b.get('counts_as_ball', True)]
            runs_in_over = sum(b.get("runs", 0) for b in valid_balls)
            wickets_in_over = any(b.get("wicket", False) for b in valid_balls)
            if runs_in_over == 0 and not wickets_in_over:
                self.current_bowler["maidens"] += 1
        self.current_over_balls = []
        self.switch_strike()
        self.waiting_for_next_bowler = True

    def set_next_bowler(self, bowler_name):
        if not self.waiting_for_next_bowler:
            return {"error": "Not waiting for next bowler"}
        self.current_bowler = {
            "name": bowler_name,
            "overs": 0,
            "maidens": 0,
            "runs": 0,
            "wickets": 0,
            "balls": 0
        }
        self.waiting_for_next_bowler = False
        self.update_current_stats()
        return {"success": True}

    def switch_strike(self):
        if self.striker and self.non_striker:
            self.striker, self.non_striker = self.non_striker, self.striker

    def swap_batsmen(self):
        if self.waiting_for_new_batsman:
            return {"error": "Please add new batsman first"}
        if self.waiting_for_wicket_type:
            return {"error": "Please complete wicket selection first"}
        if self.striker and self.non_striker:
            self.striker, self.non_striker = self.non_striker, self.striker
        self.update_current_stats()
        return {"success": True}

    def retire_batsman(self):
        if self.waiting_for_new_batsman:
            return {"error": "Please add new batsman first"}
        if self.striker:
            self.total_wickets += 1
            self.fallen_wicket_batsman = self.striker.copy()
            self.striker = None
            self.waiting_for_new_batsman = True
        self.update_current_stats()
        return {"success": True}

    def end_innings(self):
        self.innings_ended = True
        self.waiting_for_next_bowler = False
        self.waiting_for_new_batsman = False
        self.waiting_for_wicket_type = False

        if self.current_innings == 1:
            # Save first innings snapshot
            self.first_innings_runs = self.total_runs
            self.first_innings_wickets = self.total_wickets
            overs = self.total_balls // 6
            balls = self.total_balls % 6
            self.first_innings_overs = f"{overs}.{balls}"
            self.first_innings_extras = self.extras.copy()

            # Save batsmen (all who batted)
            all_batsmen = []
            for b in self.batsmen_list:
                if b.get('name'):
                    sr = (b['runs'] / b['balls'] * 100) if b['balls'] > 0 else 0
                    all_batsmen.append({
                        'name': b['name'],
                        'runs': b['runs'],
                        'balls': b['balls'],
                        'fours': b['fours'],
                        'sixes': b['sixes'],
                        'sr': round(sr, 2),
                        'is_out': True,
                        'is_striker': False
                    })
            if self.striker and self.striker.get('name'):
                sr = (self.striker['runs'] / self.striker['balls'] * 100) if self.striker['balls'] > 0 else 0
                all_batsmen.append({
                    'name': self.striker['name'],
                    'runs': self.striker['runs'],
                    'balls': self.striker['balls'],
                    'fours': self.striker['fours'],
                    'sixes': self.striker['sixes'],
                    'sr': round(sr, 2),
                    'is_out': False,
                    'is_striker': True
                })
            if self.non_striker and self.non_striker.get('name'):
                sr = (self.non_striker['runs'] / self.non_striker['balls'] * 100) if self.non_striker['balls'] > 0 else 0
                all_batsmen.append({
                    'name': self.non_striker['name'],
                    'runs': self.non_striker['runs'],
                    'balls': self.non_striker['balls'],
                    'fours': self.non_striker['fours'],
                    'sixes': self.non_striker['sixes'],
                    'sr': round(sr, 2),
                    'is_out': False,
                    'is_striker': False
                })
            self.first_innings_batsmen = all_batsmen

            # Save bowlers
            bowler_stats = {}
            for ball in self.ball_history:
                bowler = ball.get('bowler')
                if bowler and bowler != '-':
                    if bowler not in bowler_stats:
                        bowler_stats[bowler] = {'overs': 0, 'runs': 0, 'wickets': 0, 'balls': 0}
                    if ball.get('wicket'):
                        bowler_stats[bowler]['wickets'] += 1
                    runs = ball.get('runs', 0) + ball.get('extra_runs', 0)
                    bowler_stats[bowler]['runs'] += runs
                    if ball.get('counts_as_ball', True):
                        bowler_stats[bowler]['balls'] += 1
                        bowler_stats[bowler]['overs'] = bowler_stats[bowler]['balls'] / 6
            all_bowlers = []
            for name, stats in bowler_stats.items():
                economy = (stats['runs'] / stats['overs']) if stats['overs'] > 0 else 0
                all_bowlers.append({
                    'name': name,
                    'overs': round(stats['overs'], 1),
                    'maidens': 0,
                    'runs': stats['runs'],
                    'wickets': stats['wickets'],
                    'economy': round(economy, 2)
                })
            self.first_innings_bowlers = all_bowlers

            # Set up second innings
            self.target = self.total_runs + 1
            self.current_innings = 2
            self.batting_team, self.bowling_team = self.bowling_team, self.batting_team

            # Reset stats for second innings
            self.total_runs = 0
            self.total_wickets = 0
            self.total_balls = 0
            self.extras = {"wide": 0, "no_ball": 0, "byes": 0, "leg_byes": 0}
            self.ball_history = []
            self.partnership_runs = 0
            self.partnership_balls = 0
            self.current_over_balls = []
            self.bowlers_used = []
            self.batsmen_list = []
            self.striker = None
            self.non_striker = None
            self.current_bowler = None
            self.waiting_for_second_innings_setup = True

        else:
            self.match_ended = True

        self.update_current_stats()

    def start_second_innings(self):
        if not self.waiting_for_second_innings_setup:
            return {"error": "Not waiting for second innings setup"}
        return {"success": True}

    def setup_second_innings(self, striker_name, non_striker_name, bowler_name):
        if not self.waiting_for_second_innings_setup:
            return {"error": "Not waiting for second innings setup"}
    
        self.striker = {
            "name": striker_name,
            "runs": 0,
            "balls": 0,
            "fours": 0,
            "sixes": 0,
            "out": False
        }
        self.non_striker = {
            "name": non_striker_name,
            "runs": 0,
            "balls": 0,
            "fours": 0,
            "sixes": 0,
            "out": False
        }
        self.current_bowler = {
            "name": bowler_name,
            "overs": 0,
            "maidens": 0,
            "runs": 0,
            "wickets": 0,
            "balls": 0
        }
        self.bowlers_used.append(bowler_name)
        self.waiting_for_second_innings_setup = False
        self.innings_ended = False
        self.current_innings = 2
        self.update_current_stats()
        return {"success": True}

    def get_match_status(self):
        overs = self.total_balls // 6
        balls = self.total_balls % 6
        overs_display = f"{overs}.{balls}"
        crr = (self.total_runs * 6) / self.total_balls if self.total_balls > 0 else 0

        return {
            "match_id": self.match_id,
            "host_team": self.host_team,
            "visitor_team": self.visitor_team,
            "batting_team": self.batting_team,
            "bowling_team": self.bowling_team,
            "current_innings": self.current_innings,
            "total_runs": self.total_runs,
            "total_wickets": self.total_wickets,
            "overs": overs_display,
            "crr": round(crr, 2),
            "target": self.target,
            "first_innings_runs": self.first_innings_runs,
            "first_innings_wickets": self.first_innings_wickets,
            "first_innings_overs": self.first_innings_overs,
            "first_innings_batsmen": self.first_innings_batsmen,
            "first_innings_bowlers": self.first_innings_bowlers,
            "first_innings_extras": self.first_innings_extras,
            "striker": self.striker if self.striker else {"name": "-", "runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": True},
            "non_striker": self.non_striker if self.non_striker else {"name": "-", "runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False},
            "current_bowler": self.current_bowler if self.current_bowler else {"name": "-", "overs": 0, "maidens": 0, "runs": 0, "wickets": 0, "balls": 0},
            "extras": self.extras,
            "partnership_runs": self.partnership_runs,
            "partnership_balls": self.partnership_balls,
            "overs_limit": self.overs_limit,
            "match_started": self.match_started,
            "match_ended": self.match_ended,
            "innings_ended": self.innings_ended,
            "waiting_for_next_bowler": self.waiting_for_next_bowler,
            "waiting_for_new_batsman": self.waiting_for_new_batsman,
            "waiting_for_wicket_type": self.waiting_for_wicket_type,
            "waiting_for_second_innings_setup": self.waiting_for_second_innings_setup,
            "bowlers_used": self.bowlers_used,
            "current_over_balls": self.current_over_balls,
            "ball_history": self.ball_history[-12:],
            "current_batsmen": self.current_batsmen,
            "current_bowlers": self.current_bowlers
        }


# ------------------ Routes ------------------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/scoreboard')
def scoreboard():
    return render_template('scoreboard.html')

@app.route('/match/setup', methods=['GET', 'POST'])
def match_setup():
    if request.method == 'POST':
        match = CricketMatch()
        match.host_team = request.form.get('host_team')
        match.visitor_team = request.form.get('visitor_team')
        match.overs_limit = int(request.form.get('overs', 16))

        toss_winner = match.host_team if request.form.get('toss_winner') == 'host' else match.visitor_team
        if request.form.get('toss_decision') == 'bat':
            match.batting_team = toss_winner
            match.bowling_team = match.visitor_team if toss_winner == match.host_team else match.host_team
        else:
            match.bowling_team = toss_winner
            match.batting_team = match.visitor_team if toss_winner == match.host_team else match.host_team

        active_matches[match.match_id] = match
        return redirect(url_for('select_players', match_id=match.match_id))
    return render_template('match_setup.html')

@app.route('/match/select-players/<match_id>', methods=['GET', 'POST'])
def select_players(match_id):
    match = active_matches.get(match_id)
    if not match:
        return redirect(url_for('index'))
    if request.method == 'POST':
        match.striker["name"] = request.form.get('striker')
        match.non_striker["name"] = request.form.get('non_striker')
        match.current_bowler["name"] = request.form.get('opening_bowler')
        match.bowlers_used.append(request.form.get('opening_bowler'))
        match.match_started = True
        match.update_current_stats()
        return redirect(url_for('live_match', match_id=match_id))
    return render_template('select_players.html', match=match)

@app.route('/match/second-innings/<match_id>', methods=['GET', 'POST'])
def second_innings_setup(match_id):
    match = active_matches.get(match_id)
    if not match:
        return redirect(url_for('index'))
    if request.method == 'POST':
        striker = request.form.get('striker')
        non_striker = request.form.get('non_striker')
        bowler = request.form.get('opening_bowler')
        result = match.setup_second_innings(striker, non_striker, bowler)
        if result.get('success'):
            return redirect(url_for('live_match', match_id=match_id))
        else:
            return render_template('second_innings_setup.html', match=match, error=result.get('error'))
    return render_template('second_innings_setup.html', match=match)

@app.route('/match/live/<match_id>')
def live_match(match_id):
    match = active_matches.get(match_id)
    if not match:
        return redirect(url_for('index'))
    if match.waiting_for_second_innings_setup:
        return redirect(url_for('second_innings_setup', match_id=match_id))
    return render_template('live_match.html', match=match)


# ------------------ API Endpoints ------------------
@app.route('/api/active-matches', methods=['GET'])
def get_active_matches():
    active = []
    for match_id, m in active_matches.items():
        # Determine current batting/bowling teams
        batting = m.batting_team if m.current_innings == 1 else m.bowling_team
        bowling = m.bowling_team if m.current_innings == 1 else m.batting_team

        # Recent balls
        recent = []
        for ball in m.ball_history[-8:]:
            if ball.get('wicket'):
                recent.append('🪃')
            elif ball.get('extra_type'):
                if ball['extra_type'] == 'wide':
                    recent.append('Wd')
                elif ball['extra_type'] == 'no_ball':
                    recent.append(f"Nb+{ball.get('extra_runs',0)}")
                else:
                    recent.append(ball['extra_type'][:2])
            else:
                recent.append(str(ball.get('runs',0)))

        overs_display = f"{m.total_balls//6}.{m.total_balls%6}"

        # Fall of wickets
        fow = []
        wkt = 1
        for ball in m.ball_history:
            if ball.get('wicket'):
                fow.append(f"{wkt}-{ball.get('wicket_batsman','')} ({ball.get('batsman_runs',0)})")
                wkt += 1

        # First innings data
        first_innings = None
        if m.first_innings_runs > 0 or m.current_innings == 2:
            first_innings = {
                'runs': m.first_innings_runs,
                'wickets': m.first_innings_wickets,
                'overs': m.first_innings_overs,
                'batsmen': m.first_innings_batsmen,
                'bowlers': m.first_innings_bowlers,
                'extras': m.first_innings_extras
            }

        active.append({
            'match_id': match_id,
            'team1': m.host_team,
            'team2': m.visitor_team,
            'batting_team': batting,
            'bowling_team': bowling,
            'runs': m.total_runs,
            'wickets': m.total_wickets,
            'overs': overs_display,
            'crr': round((m.total_runs * 6) / m.total_balls, 2) if m.total_balls > 0 else 0,
            'target': m.target if m.current_innings == 2 else None,
            'current_innings': m.current_innings,
            'status': 'Live' if not m.match_ended else 'Completed',
            'first_innings': first_innings,
            'batsmen': m.current_batsmen,
            'bowlers': m.current_bowlers,
            'recent_balls': ' · '.join(recent) if recent else '-',
            'fall_of_wickets': ' | '.join(fow) if fow else 'No wickets yet',
            'extras': {
                'total': sum(m.extras.values()),
                'wd': m.extras.get('wide', 0),
                'nb': m.extras.get('no_ball', 0),
                'byes': m.extras.get('byes', 0),
                'leg_byes': m.extras.get('leg_byes', 0)
            }
        })
    return jsonify(active)


@app.route('/api/match/<match_id>/status', methods=['GET'])
def get_match_status(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    return jsonify(m.get_match_status())


@app.route('/api/match/<match_id>/runs', methods=['POST'])
def add_runs(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    data = request.json
    result = m.add_runs(data.get('runs', 0))
    return jsonify(result)


@app.route('/api/match/<match_id>/wicket/prepare', methods=['POST'])
def prepare_wicket(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    result = m.prepare_wicket()
    return jsonify(result)


@app.route('/api/match/<match_id>/wicket/confirm', methods=['POST'])
def confirm_wicket(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    data = request.json
    wicket_type = data.get('wicket_type')
    fielder = data.get('fielder')
    if not wicket_type:
        return jsonify({"error": "Wicket type required"}), 400
    result = m.add_wicket(wicket_type, fielder)
    return jsonify(result)


@app.route('/api/match/<match_id>/new-batsman', methods=['POST'])
def new_batsman(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    data = request.json
    batsman_name = data.get('batsman_name')
    if not batsman_name:
        return jsonify({"error": "Batsman name required"}), 400
    result = m.add_new_batsman(batsman_name)
    return jsonify(result)


@app.route('/api/match/<match_id>/extra', methods=['POST'])
def add_extra(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    data = request.json
    extra_type = data.get('extra_type')
    runs = data.get('runs', 0)
    result = m.add_extra(extra_type, runs)
    return jsonify(result)


@app.route('/api/match/<match_id>/next-bowler', methods=['POST'])
def next_bowler(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    data = request.json
    bowler_name = data.get('bowler_name')
    if not bowler_name:
        return jsonify({"error": "Bowler name required"}), 400
    result = m.set_next_bowler(bowler_name)
    return jsonify(result)


@app.route('/api/match/<match_id>/swap-batsmen', methods=['POST'])
def swap_batsmen(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    result = m.swap_batsmen()
    return jsonify(result)


@app.route('/api/match/<match_id>/retire', methods=['POST'])
def retire_batsman(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    result = m.retire_batsman()
    return jsonify(result)


@app.route('/api/match/<match_id>/start-second-innings', methods=['POST'])
def start_second_innings(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    result = m.start_second_innings()
    return jsonify(result)


@app.route('/api/match/<match_id>/save-result', methods=['POST'])
def save_match_result(match_id):
    """Save completed match result to database"""
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    
    data = request.json
    match_data = data.get('match_data', {})
    
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        # Check if match already exists
        cursor.execute("SELECT * FROM matches WHERE match_id = ?", (match_id,))
        existing = cursor.fetchone()
        
        if existing:
            # Update existing match
            cursor.execute('''
                UPDATE matches SET 
                    host_team = ?, visitor_team = ?,
                    first_innings_runs = ?, first_innings_wickets = ?, first_innings_overs = ?,
                    second_innings_runs = ?, second_innings_wickets = ?, second_innings_overs = ?,
                    target = ?, winner = ?, result = ?, status = ?, match_date = ?
                WHERE match_id = ?
            ''', (
                m.host_team, m.visitor_team,
                m.first_innings_runs, m.first_innings_wickets, m.first_innings_overs,
                m.total_runs if m.current_innings == 2 else 0,
                m.total_wickets if m.current_innings == 2 else 0,
                m.overs if m.current_innings == 2 else '0.0',
                m.target,
                data.get('winner', ''),
                data.get('result', ''),
                'completed',
                datetime.now().isoformat(),
                match_id
            ))
        else:
            # Insert new match
            cursor.execute('''
                INSERT INTO matches (
                    match_id, host_team, visitor_team,
                    first_innings_runs, first_innings_wickets, first_innings_overs,
                    second_innings_runs, second_innings_wickets, second_innings_overs,
                    target, winner, result, status, match_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                match_id,
                m.host_team, m.visitor_team,
                m.first_innings_runs, m.first_innings_wickets, m.first_innings_overs,
                m.total_runs if m.current_innings == 2 else 0,
                m.total_wickets if m.current_innings == 2 else 0,
                m.overs if m.current_innings == 2 else '0.0',
                m.target,
                data.get('winner', ''),
                data.get('result', ''),
                'completed',
                datetime.now().isoformat()
            ))
        
        # Save batting stats
        cursor.execute("DELETE FROM batting_stats WHERE match_id = ?", (match_id,))
        for batsman in m.first_innings_batsmen:
            if batsman.get('name'):
                cursor.execute('''
                    INSERT INTO batting_stats (match_id, innings, player_name, runs, balls, fours, sixes)
                    VALUES (?, 1, ?, ?, ?, ?, ?)
                ''', (match_id, batsman['name'], batsman['runs'], batsman['balls'], batsman['fours'], batsman['sixes']))
        
        # Save bowling stats
        cursor.execute("DELETE FROM bowling_stats WHERE match_id = ?", (match_id,))
        for bowler in m.first_innings_bowlers:
            if bowler.get('name'):
                cursor.execute('''
                    INSERT INTO bowling_stats (match_id, innings, player_name, overs, maidens, runs, wickets)
                    VALUES (?, 1, ?, ?, ?, ?, ?)
                ''', (match_id, bowler['name'], bowler['overs'], bowler['maidens'], bowler['runs'], bowler['wickets']))
        
        conn.commit()
        conn.close()
        
        # Remove from active matches
        if match_id in active_matches:
            del active_matches[match_id]
        
        return jsonify({"success": True, "message": "Match saved successfully"})
        
    except Exception as e:
        print(f"Error saving match: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/recent-matches', methods=['GET'])
def get_recent_matches():
    """Get recent matches from database"""
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM matches 
            WHERE status = 'completed' 
            ORDER BY match_date DESC 
            LIMIT 20
        ''')
        
        matches = cursor.fetchall()
        result = []
        
        for match in matches:
            result.append({
                'match_id': match['match_id'],
                'team1': match['host_team'],
                'team2': match['visitor_team'],
                'score1': f"{match['first_innings_runs']}/{match['first_innings_wickets']} ({match['first_innings_overs']})",
                'score2': f"{match['second_innings_runs']}/{match['second_innings_wickets']} ({match['second_innings_overs']})",
                'winner': match['winner'],
                'result': match['result'],
                'date': match['match_date']
            })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        print(f"Error getting recent matches: {e}")
        return jsonify([])


@app.route('/api/match/<match_id>/undo', methods=['POST'])
def undo_last_ball(match_id):
    m = active_matches.get(match_id)
    if not m:
        return jsonify({"error": "Match not found"}), 404
    # Simple undo (removes last ball) – implement as needed
    if m.ball_history:
        last = m.ball_history.pop()
        if not last.get('wicket'):
            runs = last.get('runs', 0)
            extra_runs = last.get('extra_runs', 0)
            total = runs + extra_runs
            m.total_runs -= total
            if m.striker and last.get('batsman') == m.striker.get('name'):
                m.striker["runs"] -= runs
                if runs > 0:
                    m.striker["balls"] -= 1
                if runs == 4:
                    m.striker["fours"] -= 1
                elif runs == 6:
                    m.striker["sixes"] -= 1
            elif m.non_striker and last.get('batsman') == m.non_striker.get('name'):
                m.non_striker["runs"] -= runs
                if runs > 0:
                    m.non_striker["balls"] -= 1
                if runs == 4:
                    m.non_striker["fours"] -= 1
                elif runs == 6:
                    m.non_striker["sixes"] -= 1
            if m.current_bowler and last.get('bowler') == m.current_bowler.get('name'):
                m.current_bowler["runs"] -= total
                if last.get('counts_as_ball', True):
                    m.current_bowler["balls"] -= 1
            if last.get('counts_as_ball', True):
                m.total_balls -= 1
        else:
            m.total_wickets -= 1
            if m.current_bowler:
                m.current_bowler["wickets"] -= 1
                if last.get('counts_as_ball', True):
                    m.current_bowler["balls"] -= 1
            if last.get('counts_as_ball', True):
                m.total_balls -= 1
            if m.waiting_for_new_batsman:
                m.waiting_for_new_batsman = False
                if m.fallen_wicket_batsman:
                    m.striker = m.fallen_wicket_batsman
                    m.fallen_wicket_batsman = None
        if m.current_over_balls and m.current_over_balls[-1] == last:
            m.current_over_balls.pop()
        m.update_current_stats()
    return jsonify({"success": True})


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)