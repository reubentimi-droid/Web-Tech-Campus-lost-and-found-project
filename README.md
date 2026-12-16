# Campus Lost and Found

Web app for posting and finding lost items on campus. Python (Flask), MySQL on AWS RDS, deployed on Elastic Beanstalk.


## Run locally
```
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cd backend
python main.py
```
Then open the port 5000 link. Uses a local SQLite file unless `DATABASE_URL` is set.

## MySQL / RDS
Run `database/database.sql` once, then:
```
export DATABASE_URL="mysql+pymysql://USER:PASSWORD@HOST:3306/campus_lost_found"
export SECRET_KEY="any-long-random-string"
```
Make an admin (from `backend/`): `flask --app main make-admin you@wayne.edu`
