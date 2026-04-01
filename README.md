# 🏏 Cricket Scorer Pro

A professional, full-featured cricket scoring web application built with Flask and SQLite. Score matches in real-time with comprehensive statistics tracking, wicket types, extras, and automatic innings transitions.

## 📋 Table of Contents
- [Features](#features)
- [Technologies Used](#technologies-used)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [How to Use](#how-to-use)
- [Screenshots](#screenshots)
- [API Endpoints](#api-endpoints)
- [Database Structure](#database-structure)
- [Project Structure](#project-structure)
- [Contributing](#contributing)
- [License](#license)

## ✨ Features

### 🎯 Core Features
- **Complete Match Scoring**: Score runs (0-6), wickets, extras (wide, no ball, byes, leg byes)
- **Wicket Types**: 6 different dismissal types (Bowled, Caught, LBW, Run Out, Stumped, Hit Wicket)
- **Real-time Updates**: Live score updates with 2-second auto-refresh
- **Over Management**: Automatic over completion and next bowler selection
- **Innings Management**: Automatic transition to second innings with player selection
- **Target Chasing**: Display target and runs needed in second innings

### 📊 Statistics Tracking
- **Batting Statistics**: Runs, balls, 4s, 6s, strike rate
- **Bowling Statistics**: Overs, maidens, runs, wickets, economy rate
- **Partnership Tracking**: Current partnership runs and balls
- **Extras Tracking**: Wides, no balls, byes, leg byes
- **Fall of Wickets**: Track wicket numbers and batsmen out

### 🏆 Scoreboard Features
- **Live Scoreboard**: View all ongoing matches with live scores
- **Match Selector**: Switch between multiple matches
- **Both Innings Display**: View 1st and 2nd innings separately
- **Player Stats**: Complete batting and bowling cards
- **Recent Balls**: See last 8 balls with wicket indicators
- **Fall of Wickets**: Complete wicket history

### 💾 Data Persistence
- **SQLite Database**: Permanent storage of completed matches
- **Match History**: View all completed matches with results
- **Player Statistics**: Store batting and bowling stats for each match

### 📱 Responsive Design
- **Mobile-Friendly**: Fully responsive layout for all devices
- **Touch Optimized**: Large buttons for easy tapping on mobile
- **Desktop Ready**: Clean layout for desktop viewing

## 🛠 Technologies Used

- **Backend**: Python 3.10+, Flask
- **Database**: SQLite3
- **Frontend**: HTML5, CSS3, JavaScript
- **Fonts**: Google Fonts (Poppins)
- **Icons**: Emoji-based icons

## 📦 Installation

### Prerequisites
- Python 3.10 or higher
- pip (Python package manager)

### Step-by-Step Installation

1. **Clone the repository**
```bash
git clone https://github.com/yourusername/cricket-scorer.git
cd cricket-scorer
