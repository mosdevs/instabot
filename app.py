from flask import Flask, request, render_template_string
import os
import logging
from dotenv import load_dotenv
import requests
from instagrapi import Client
from apscheduler.schedulers.background import BackgroundScheduler

load_dotenv()

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'

# Set up logging
handler = logging.FileHandler('app.log')  # Create a handler writing to 'app.log'
handler.setLevel(logging.INFO)            # Set log level

formatter = logging.Formatter(
    '[%(asctime)s] %(levelname)s in %(module)s: %(message)s'
)
handler.setFormatter(formatter)

app.logger.addHandler(handler)            # Attach handler to app.logger
app.logger.setLevel(logging.INFO)         # Set overall log level

# Ensure the upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

@app.route('/')
def upload_form():
    app.logger.info("Index page accessed.")
    return render_template_string('''
    <!doctype html>
    <title>Upload new Post</title>
    <h1>Upload new Post</h1>
    <form method=post enctype=multipart/form-data action="/upload">
      <input type=file name=file>
      <input type=text name=caption>
      <input type=submit value=Upload>
    </form>
    ''')

def post_to_instagram(image_url, caption):
    user_id = os.environ.get("INSTAGRAM_USER_ID")
    access_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")

    # Create media container
    post_url = f"https://graph.facebook.com/v13.0/{user_id}/media"
    payload = {
        'image_url': image_url,
        'caption': caption,
        'access_token': access_token
    }
    r = requests.post(post_url, data=payload)
    if r.status_code != 200:
        app.logger.error(f"Error creating media container: {r.text}")
        return None
    creation_id = r.json()['id']

    # Publish media container
    publish_url = f"https://graph.facebook.com/v13.0/{user_id}/media_publish"
    payload = {
        'creation_id': creation_id,
        'access_token': access_token
    }
    r = requests.post(publish_url, data=payload)
    if r.status_code != 200:
        app.logger.error(f"Error publishing media container: {r.text}")
        return None
    return r.json()['id']

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        app.logger.error('No file part in the request.')
        return 'No file part'
    file = request.files['file']
    if file.filename == '':
        app.logger.warning('No selected file.')
        return 'No selected file'
    if file:
        filename = file.filename
        caption = request.form['caption']
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(image_path)
        app.logger.info(f"Uploaded file: {filename}")
        app.logger.info(f"Caption: {caption}")

        # For the purpose of this example, we'll need a publicly accessible URL for the image.
        # In a real application, you would upload the image to a hosting service (e.g., S3)
        # and get a public URL. For now, we will just simulate this.
        # This will not work unless the server is publicly accessible.
        image_url = request.host_url + os.path.join(app.config['UPLOAD_FOLDER'], filename)

        post_id = post_to_instagram(image_url, caption)
        if post_id:
            return f'File {filename} uploaded and posted to Instagram with post ID: {post_id}'
        else:
            return 'Failed to post to Instagram.'

def reply_to_comment(comment_id, message):
    access_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    url = f"https://graph.facebook.com/v13.0/{comment_id}/replies"
    payload = {
        'message': message,
        'access_token': access_token
    }
    r = requests.post(url, data=payload)
    if r.status_code != 200:
        app.logger.error(f"Error replying to comment: {r.text}")
        return None
    return r.json()['id']

@app.route('/webhook', methods=['GET', 'POST'])
def webhook():
    if request.method == 'GET':
        # Webhook verification
        if request.args.get('hub.verify_token') == os.environ.get("WEBHOOK_VERIFY_TOKEN"):
            return request.args.get('hub.challenge')
        else:
            return 'Error, invalid verification token'
    elif request.method == 'POST':
        # Handle comment notifications
        data = request.get_json()
        app.logger.info(f"Received webhook data: {data}")

        # Process the comment and post a reply
        if 'entry' in data:
            for entry in data['entry']:
                for change in entry['changes']:
                    if change['field'] == 'comments':
                        comment_id = change['value']['id']
                        reply_to_comment(comment_id, "Thanks for your comment!")
        return 'success'

def send_dm(username, message):
    cl = Client()
    cl.login(os.environ.get("INSTAGRAM_USERNAME"), os.environ.get("INSTAGRAM_PASSWORD"))
    user_id = cl.user_id_from_username(username)
    cl.direct_send(message, [user_id])
    app.logger.info(f"Sent DM to {username}")

@app.route('/send_dm')
def send_dm_route():
    username = request.args.get('username')
    message = request.args.get('message')
    if not username or not message:
        return 'Please provide a username and a message'
    send_dm(username, message)
    return f'Sent DM to {username}'

def get_insights(metrics):
    user_id = os.environ.get("INSTAGRAM_USER_ID")
    access_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    url = f"https://graph.facebook.com/v13.0/{user_id}/insights"
    params = {
        'metric': ','.join(metrics),
        'period': 'day',
        'access_token': access_token
    }
    r = requests.get(url, params=params)
    if r.status_code != 200:
        app.logger.error(f"Error getting insights: {r.text}")
        return None
    return r.json()

@app.route('/insights')
def insights():
    metrics = ['impressions', 'reach', 'profile_views']
    data = get_insights(metrics)
    if data:
        return data
    else:
        return 'Failed to get insights.'

def generate_caption(image_url):
    # TODO: Integrate with an AI service to generate a caption for the image.
    # This is a placeholder implementation.
    return f"This is a generated caption for the image at {image_url}"

@app.route('/generate_caption')
def generate_caption_route():
    image_url = request.args.get('image_url')
    if not image_url:
        return 'Please provide an image_url'
    caption = generate_caption(image_url)
    return caption

def scheduled_task():
    app.logger.info("This is a scheduled task.")

if __name__ == '__main__':
    scheduler = BackgroundScheduler()
    scheduler.add_job(func=scheduled_task, trigger="interval", seconds=10)
    scheduler.start()
    app.run(debug=True, use_reloader=False)
