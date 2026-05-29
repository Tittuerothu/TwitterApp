from fastapi import FastAPI, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import google.oauth2.id_token
from google.auth.transport import requests
from pymongo.mongo_client import MongoClient
from pymongo.server_api import ServerApi
import starlette.status as status
from bson import ObjectId
import datetime
import urllib.parse
from azure.storage.blob import BlobServiceClient, AccessPolicy, ContainerSasPermissions, PublicAccess
from datetime import timedelta
from typing import Optional

username = urllib.parse.quote_plus("tittu200114_db_user")
password = urllib.parse.quote_plus("Tittu@2003")
uri = f"mongodb+srv://{username}:{password}@cluster0.sdzrjja.mongodb.net/?appName=Cluster0"

client = MongoClient(uri, server_api=ServerApi('1'))

try:
    client.admin.command('ping')
    print("Pinged your deployment. You successfully connected to MongoDB!")
except Exception as e:
    print(e)

db = client['A2-3195210']
user_collection = db['users']
tweet_collection = db['tweets']

azure_connection_string = (
    "DefaultEndpointsProtocol=http;"
    "AccountName=devstoreaccount1;"
    "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
    "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
)

azure_service_client = BlobServiceClient.from_connection_string(azure_connection_string)
azure_container_name = "3195210-twitter-clone"

azure_container_client = azure_service_client.get_container_client(azure_container_name)
try:
    azure_container_client.create_container()
except Exception:
    print("container exists")

try:
    container_service_client = azure_service_client.get_container_client(azure_container_name)
    existing_policies = container_service_client.get_container_access_policy()
    access_policy = AccessPolicy(
        permission=ContainerSasPermissions(read=True),
        expiry=datetime.datetime.now() + timedelta(hours=24),
        start=datetime.datetime.now() - timedelta(minutes=1)
    )
    identifiers = {'read': access_policy}
    existing_policies['public_access'] = 'blob'
    azure_container_client.set_container_access_policy(
        signed_identifiers=identifiers,
        public_access=PublicAccess.CONTAINER
    )
except Exception as e:
    print(e)

app = FastAPI()
app.mount('/static', StaticFiles(directory='static'), name='static')
templates = Jinja2Templates(directory='templates')
firebase_request_adapter = requests.Request()

def validateFirebaseToken(id_token):
    if not id_token:
        return None
    user_token = None
    try:
        user_token = google.oauth2.id_token.verify_firebase_token(
            id_token, firebase_request_adapter)
    except ValueError as err:
        print(str(err))
    return user_token


def getUser(user_token):
    user = user_collection.find_one({'user_id': user_token['user_id']})
    if not user:
        user_dict = {
            'user_id': user_token['user_id'],
            'username': '',
            'profile_pic': '',
            'bio': '',
            'following': [],
            'tweet_ids': [],
            'retweet_ids': []
        }
        user_collection.insert_one(user_dict)
        user = user_collection.find_one({'user_id': user_token['user_id']})
    return user

async def uploadImageToAzurite(file: UploadFile, folder: str, name: str) -> str:
    filename = file.filename.lower()
    extension = filename.split('.')[-1]
    blob_name = f"{folder}/{name}.{extension}"
    blob_client = azure_container_client.get_blob_client(blob_name)
    content = await file.read()
    blob_client.upload_blob(content, overwrite=True)
    return blob_client.url


def buildTweetList(tweet_ids, current_user_id):
    tweet_list = []
    for tweet_id in tweet_ids:
        tweet = tweet_collection.find_one({'_id': tweet_id})
        if tweet:
            tweet_user = user_collection.find_one({'user_id': tweet['user_id']})
            if tweet_user:
                tweet['username'] = tweet_user['username']
                tweet['profile_pic'] = tweet_user.get('profile_pic', '')
            else:
                tweet['username'] = 'unknown'
                tweet['profile_pic'] = ''
            tweet['is_own'] = tweet['user_id'] == current_user_id
            tweet['id_str'] = str(tweet['_id'])
            tweet['is_retweet'] = False
            tweet_list.append(tweet)
    return tweet_list


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)

    if not user_token:
        return templates.TemplateResponse('index.html', {
            'request': request,
            'user_token': None,
            'error_message': None,
            'user_info': None,
            'tweets': []
        })

    user = getUser(user_token)

    if user['username'] == '':
        return RedirectResponse('/set-username', status_code=status.HTTP_302_FOUND)

    # collect all user_ids for timeline
    timeline_user_ids = [user['user_id']] + user.get('following', [])

    # get all regular tweets from these users
    timeline_tweets = list(tweet_collection.find({
        'user_id': {'$in': timeline_user_ids},
        'is_retweet': {'$ne': True}
    }))

    # process regular tweets
    for tweet in timeline_tweets:
        tweet_user = user_collection.find_one({'user_id': tweet['user_id']})
        if tweet_user:
            tweet['username'] = tweet_user['username']
            tweet['profile_pic'] = tweet_user.get('profile_pic', '')
        else:
            tweet['username'] = 'unknown'
            tweet['profile_pic'] = ''
        tweet['is_own'] = tweet['user_id'] == user['user_id']
        tweet['id_str'] = str(tweet['_id'])
        tweet['is_retweet'] = False
        tweet['retweeted_by'] = None

    # get retweets from current user and following
    retweet_entries = list(tweet_collection.find({
        'is_retweet': True,
        'retweeted_by_id': {'$in': timeline_user_ids}
    }))

    for rt in retweet_entries:
        original = tweet_collection.find_one({'_id': rt['original_tweet_id']})
        if original:
            original_user = user_collection.find_one({'user_id': original['user_id']})
            rt_user = user_collection.find_one({'user_id': rt['retweeted_by_id']})

            rt['username'] = original_user['username'] if original_user else 'unknown'
            rt['profile_pic'] = original_user.get('profile_pic', '') if original_user else ''
            rt['content'] = original['content']
            rt['image_url'] = original.get('image_url', '')
            rt['timestamp'] = rt['timestamp']
            rt['is_own'] = original['user_id'] == user['user_id']
            rt['id_str'] = str(rt['_id'])
            rt['is_retweet'] = True
            rt['retweeted_by'] = rt_user['username'] if rt_user else 'unknown'
            rt['original_id_str'] = str(original['_id'])
            timeline_tweets.append(rt)

    # sort and limit to 20
    timeline_tweets.sort(key=lambda x: x['timestamp'], reverse=True)
    timeline_tweets = timeline_tweets[:20]

    return templates.TemplateResponse('index.html', {
        'request': request,
        'user_token': user_token,
        'error_message': 'No error here',
        'user_info': user,
        'tweets': timeline_tweets
    })


@app.get("/set-username", response_class=HTMLResponse)
async def setUsernameForm(request: Request):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse('set_username.html', {
        'request': request,
        'user_token': user_token,
        'error_message': None
    })

@app.post("/set-username", response_class=RedirectResponse)
async def setUsernamePost(request: Request):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    form = await request.form()
    username = form['username'].strip()

    if not username:
        return templates.TemplateResponse('set_username.html', {
            'request': request,
            'user_token': user_token,
            'error_message': 'Username cannot be empty.'
        })

    if ' ' in username:
        return templates.TemplateResponse('set_username.html', {
            'request': request,
            'user_token': user_token,
            'error_message': 'Username cannot contain spaces.'
        })

    existing = user_collection.find_one({'username': username})
    if existing:
        return templates.TemplateResponse('set_username.html', {
            'request': request,
            'user_token': user_token,
            'error_message': f'Username "{username}" is already taken.'
        })

    user_collection.update_one(
        {'user_id': user_token['user_id']},
        {'$set': {'username': username}}
    )
    return RedirectResponse('/', status_code=status.HTTP_302_FOUND)


@app.post("/add-tweet", response_class=RedirectResponse)
async def addTweet(
    request: Request,
    file: UploadFile = File(None)
):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    form = await request.form()
    content = form.get('content', '').strip()
    file = form.get('file')

    if not content or len(content) > 280:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    image_url = ''

    # handle image upload if provided
    if file and hasattr(file, 'filename') and file.filename != '':
        filename = file.filename.lower()
        if filename.endswith('.jpg') or filename.endswith('.jpeg') or filename.endswith('.png'):
            if file.content_type in ['image/jpeg', 'image/png', 'image/jpg']:
                extension = filename.split('.')[-1]
                blob_name = f"tweet_images/{user_token['user_id']}_{datetime.datetime.now().timestamp()}.{extension}"
                blob_client = azure_container_client.get_blob_client(blob_name)
                content_bytes = await file.read()
                blob_client.upload_blob(content_bytes, overwrite=True)
                image_url = blob_client.url

    tweet_dict = {
        'user_id': user_token['user_id'],
        'content': content,
        'timestamp': datetime.datetime.now(),
        'image_url': image_url,
        'is_retweet': False
    }

    new_tweet = tweet_collection.insert_one(tweet_dict)
    tweet_object_id = ObjectId(new_tweet.inserted_id)

    user = getUser(user_token)
    user_collection.update_one(
        {'user_id': user_token['user_id']},
        {'$set': {'tweet_ids': user['tweet_ids'] + [tweet_object_id]}}
    )
    return RedirectResponse('/', status_code=status.HTTP_302_FOUND)


@app.post("/delete-tweet/{tweet_id}", response_class=RedirectResponse)
async def deleteTweet(request: Request, tweet_id: str):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)
    tweet = tweet_collection.find_one({'_id': ObjectId(tweet_id)})

    if not tweet:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    # only owner can delete
    if tweet['user_id'] != user['user_id']:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    # delete image from azurite if exists
    if tweet.get('image_url') and tweet['image_url'] != '':
        try:
            blob_name = tweet['image_url'].split(f"{azure_container_name}/")[1]
            blob_client = azure_container_client.get_blob_client(blob_name)
            blob_client.delete_blob()
        except Exception as e:
            print(f"Error deleting image: {e}")

    # remove tweet from collection
    tweet_collection.delete_one({'_id': ObjectId(tweet_id)})

    # remove tweet id from user's tweet_ids
    tweet_ids = user.get('tweet_ids', [])
    tweet_ids = [tid for tid in tweet_ids if tid != ObjectId(tweet_id)]
    user_collection.update_one(
        {'user_id': user['user_id']},
        {'$set': {'tweet_ids': tweet_ids}}
    )

    return RedirectResponse('/', status_code=status.HTTP_302_FOUND)


@app.get("/edit-tweet/{tweet_id}", response_class=HTMLResponse)
async def editTweetForm(request: Request, tweet_id: str):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)
    tweet = tweet_collection.find_one({'_id': ObjectId(tweet_id)})

    if not tweet or tweet['user_id'] != user['user_id']:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    return templates.TemplateResponse('edit_tweet.html', {
        'request': request,
        'user_token': user_token,
        'user_info': user,
        'tweet': tweet,
        'tweet_id': tweet_id,
        'error_message': None
    })


@app.post("/edit-tweet/{tweet_id}", response_class=RedirectResponse)
async def editTweetPost(request: Request, tweet_id: str):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)
    tweet = tweet_collection.find_one({'_id': ObjectId(tweet_id)})

    if not tweet or tweet['user_id'] != user['user_id']:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    form = await request.form()
    content = form.get('content', '').strip()
    file = form.get('file')
    remove_image = form.get('remove_image', '')

    if not content or len(content) > 280:
        return templates.TemplateResponse('edit_tweet.html', {
            'request': request,
            'user_token': user_token,
            'user_info': user,
            'tweet': tweet,
            'tweet_id': tweet_id,
            'error_message': 'Tweet cannot be empty or over 280 characters.'
        })

    image_url = tweet.get('image_url', '')

    # remove image if requested
    if remove_image == 'yes' and image_url:
        try:
            blob_name = image_url.split(f"{azure_container_name}/")[1]
            blob_client = azure_container_client.get_blob_client(blob_name)
            blob_client.delete_blob()
        except Exception as e:
            print(f"Error deleting image: {e}")
        image_url = ''

    # upload new image if provided
    if file and hasattr(file, 'filename') and file.filename != '':
        filename = file.filename.lower()
        if filename.endswith('.jpg') or filename.endswith('.jpeg') or filename.endswith('.png'):
            if file.content_type in ['image/jpeg', 'image/png', 'image/jpg']:
                # delete old image first
                if image_url:
                    try:
                        blob_name = image_url.split(f"{azure_container_name}/")[1]
                        blob_client = azure_container_client.get_blob_client(blob_name)
                        blob_client.delete_blob()
                    except Exception as e:
                        print(f"Error deleting old image: {e}")

                extension = filename.split('.')[-1]
                blob_name = f"tweet_images/{user['user_id']}_{datetime.datetime.now().timestamp()}.{extension}"
                blob_client = azure_container_client.get_blob_client(blob_name)
                content_bytes = await file.read()
                blob_client.upload_blob(content_bytes, overwrite=True)
                image_url = blob_client.url

    # update tweet
    tweet_collection.update_one(
        {'_id': ObjectId(tweet_id)},
        {'$set': {
            'content': content,
            'image_url': image_url
        }}
    )

    return RedirectResponse('/', status_code=status.HTTP_302_FOUND)


@app.get("/edit-bio", response_class=HTMLResponse)
async def editBioForm(request: Request):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)
    if user['username'] == '':
        return RedirectResponse('/set-username', status_code=status.HTTP_302_FOUND)

    return templates.TemplateResponse('edit_bio.html', {
        'request': request,
        'user_token': user_token,
        'user_info': user,
        'error_message': None
    })


@app.post("/edit-bio", response_class=RedirectResponse)
async def editBioPost(request: Request):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)
    form = await request.form()
    bio = form['bio'].strip()

    if len(bio) > 280:
        return templates.TemplateResponse('edit_bio.html', {
            'request': request,
            'user_token': user_token,
            'user_info': user,
            'error_message': 'Bio cannot be more than 280 characters.'
        })

    user_collection.update_one(
        {'user_id': user_token['user_id']},
        {'$set': {'bio': bio}}
    )
    return RedirectResponse(f"/profile/{user['username']}", status_code=status.HTTP_302_FOUND)


@app.post("/retweet/{tweet_id}", response_class=RedirectResponse)
async def retweet(request: Request, tweet_id: str):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)

    # find original tweet
    original_tweet = tweet_collection.find_one({'_id': ObjectId(tweet_id)})
    if not original_tweet:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    # dont retweet your own tweet
    if original_tweet['user_id'] == user['user_id']:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    # check if already retweeted
    existing_rt = tweet_collection.find_one({
        'is_retweet': True,
        'original_tweet_id': ObjectId(tweet_id),
        'retweeted_by_id': user['user_id']
    })
    if existing_rt:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    # create retweet document
    retweet_dict = {
        'user_id': original_tweet['user_id'],
        'retweeted_by_id': user['user_id'],
        'original_tweet_id': ObjectId(tweet_id),
        'content': original_tweet['content'],
        'image_url': original_tweet.get('image_url', ''),
        'timestamp': datetime.datetime.now(),
        'is_retweet': True
    }

    new_rt = tweet_collection.insert_one(retweet_dict)
    rt_object_id = ObjectId(new_rt.inserted_id)

    # add retweet id to user's tweet_ids so it shows on their profile
    user_collection.update_one(
        {'user_id': user['user_id']},
        {'$set': {'tweet_ids': user['tweet_ids'] + [rt_object_id]}}
    )

    return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

@app.get("/search", response_class=HTMLResponse)
async def search(request: Request):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)
    if user['username'] == '':
        return RedirectResponse('/set-username', status_code=status.HTTP_302_FOUND)

    query = request.query_params.get('q', '').strip()
    search_type = request.query_params.get('type', 'users')

    user_results = []
    tweet_results = []

    if query:
        if search_type == 'users':
            user_results = list(user_collection.find({
                'username': {'$regex': f'^{query}', '$options': 'i'}
            }))
        elif search_type == 'tweets':
            tweet_results = list(tweet_collection.find({
                'content': {'$regex': f'^{query}', '$options': 'i'},
                'is_retweet': {'$ne': True}
            }))
            for tweet in tweet_results:
                tweet_user = user_collection.find_one({'user_id': tweet['user_id']})
                tweet['username'] = tweet_user['username'] if tweet_user else 'unknown'

    return templates.TemplateResponse('search.html', {
        'request': request,
        'user_token': user_token,
        'user_info': user,
        'query': query,
        'search_type': search_type,
        'user_results': user_results,
        'tweet_results': tweet_results
    })

@app.get("/profile/{username}", response_class=HTMLResponse)
async def profilePage(request: Request, username: str):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    current_user = getUser(user_token)
    profile_user = user_collection.find_one({'username': username})

    if not profile_user:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    # get last 10 tweets including retweets
    tweet_list = []
    for tweet_id in profile_user.get('tweet_ids', []):
        tweet = tweet_collection.find_one({'_id': tweet_id})
        if tweet:
            tweet['id_str'] = str(tweet['_id'])
            tweet['is_own'] = tweet['user_id'] == current_user['user_id']

            if tweet.get('is_retweet'):
                # get original tweet info
                original = tweet_collection.find_one({'_id': tweet['original_tweet_id']})
                if original:
                    original_user = user_collection.find_one({'user_id': original['user_id']})
                    tweet['username'] = original_user['username'] if original_user else 'unknown'
                    tweet['profile_pic'] = original_user.get('profile_pic', '') if original_user else ''
                    tweet['retweeted_by'] = profile_user['username']
                    tweet['original_id_str'] = str(original['_id'])
            else:
                tweet['username'] = profile_user['username']
                tweet['profile_pic'] = profile_user.get('profile_pic', '')
                tweet['retweeted_by'] = None
                tweet['is_retweet'] = False

            tweet_list.append(tweet)

    tweet_list.sort(key=lambda x: x['timestamp'], reverse=True)
    tweet_list = tweet_list[:10]

    is_following = profile_user['user_id'] in current_user.get('following', [])
    is_own_profile = current_user['user_id'] == profile_user['user_id']

    return templates.TemplateResponse('profile.html', {
        'request': request,
        'user_token': user_token,
        'user_info': current_user,
        'profile_user': profile_user,
        'tweets': tweet_list,
        'is_following': is_following,
        'is_own_profile': is_own_profile
    })


@app.post("/follow/{username}", response_class=RedirectResponse)
async def followUser(request: Request, username: str):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    current_user = getUser(user_token)
    target_user = user_collection.find_one({'username': username})

    if not target_user:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    if current_user['user_id'] == target_user['user_id']:
        return RedirectResponse(f'/profile/{username}', status_code=status.HTTP_302_FOUND)

    following_list = current_user.get('following', [])
    if target_user['user_id'] not in following_list:
        following_list.append(target_user['user_id'])
        user_collection.update_one(
            {'user_id': current_user['user_id']},
            {'$set': {'following': following_list}}
        )

    return RedirectResponse(f'/profile/{username}', status_code=status.HTTP_302_FOUND)


@app.post("/unfollow/{username}", response_class=RedirectResponse)
async def unfollowUser(request: Request, username: str):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    current_user = getUser(user_token)
    target_user = user_collection.find_one({'username': username})

    if not target_user:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    following_list = current_user.get('following', [])
    if target_user['user_id'] in following_list:
        following_list.remove(target_user['user_id'])
        user_collection.update_one(
            {'user_id': current_user['user_id']},
            {'$set': {'following': following_list}}
        )

    return RedirectResponse(f'/profile/{username}', status_code=status.HTTP_302_FOUND)


@app.post("/upload-profile-pic", response_class=RedirectResponse)
async def uploadProfilePic(request: Request, file: UploadFile = File(...)):
    id_token = request.cookies.get('token')
    user_token = validateFirebaseToken(id_token)
    if not user_token:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    if file.filename == '':
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    allowed_types = ['image/jpeg', 'image/png', 'image/jpg']
    if file.content_type not in allowed_types:
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    filename = file.filename.lower()
    if not (filename.endswith('.jpg') or
            filename.endswith('.jpeg') or
            filename.endswith('.png')):
        return RedirectResponse('/', status_code=status.HTTP_302_FOUND)

    user = getUser(user_token)
    extension = filename.split('.')[-1]
    blob_name = f"profile_pics/{user['user_id']}.{extension}"

    blob_client = azure_container_client.get_blob_client(blob_name)
    content = await file.read()
    blob_client.upload_blob(content, overwrite=True)
    pic_url = blob_client.url

    user_collection.update_one(
        {'user_id': user_token['user_id']},
        {'$set': {'profile_pic': pic_url}}
    )
    return RedirectResponse('/', status_code=status.HTTP_302_FOUND)