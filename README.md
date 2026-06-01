# Social Media Web Application

## Overview

A full-stack social media web application inspired by Twitter/X, developed using Python, MongoDB, Firebase Authentication, and Azure Blob Storage (Azurite). The platform allows users to create and manage tweets, follow other users, retweet content, upload profile pictures, and interact through a personalised timeline.

## Features

### User Authentication

* Secure login and authentication using Firebase Authentication
* Session management with Firebase ID tokens
* Automatic user profile creation for new users

### User Profiles

* Custom username creation
* Edit user bio
* Upload and manage profile pictures
* View personal and public profiles

### Tweet Management

* Create new tweets
* Edit existing tweets
* Delete tweets
* Character limit validation (280 characters)
* Support for image attachments (JPG/PNG)

### Retweet Functionality

* Retweet posts from other users
* Prevent duplicate retweets
* Restrict users from retweeting their own posts

### Social Features

* Follow other users
* Unfollow users
* Personalised timeline based on followed accounts
* Display follower relationships

### Search System

* Search users by username
* Search tweets by content
* Dynamic search results

### Media Storage

* Image upload support
* Profile picture management
* Azure Blob Storage (Azurite) integration
* Automatic image cleanup when posts are deleted

---

## Technology Stack

### Frontend

* HTML
* CSS
* JavaScript
* Django Templates

### Backend

* Python
* Django

### Database

* MongoDB

### Authentication

* Firebase Authentication

### Cloud Storage

* Azure Blob Storage (Azurite)

---

## System Architecture

```text
User
 │
 ▼
Firebase Authentication
 │
 ▼
Django Backend
 │
 ├── MongoDB (Users & Tweets)
 │
 └── Azure Blob Storage (Images)
```

---

## Core Functionalities

| Module         | Description                                  |
| -------------- | -------------------------------------------- |
| Authentication | Secure user login and verification           |
| User Profiles  | Manage usernames, bios, and profile pictures |
| Tweets         | Create, edit, and delete tweets              |
| Retweets       | Share posts from other users                 |
| Follow System  | Follow and unfollow users                    |
| Search         | Search users and tweets                      |
| Media Storage  | Upload and manage images                     |

---

## Project Structure

```text
project/
│
├── templates/
│   ├── timeline.html
│   ├── profile.html
│   ├── search.html
│   ├── editTweet.html
│   └── editBio.html
│
├── static/
│   ├── css/
│   ├── js/
│   └── images/
│
├── views.py
├── models.py
├── urls.py
├── settings.py
└── requirements.txt
```

---

## Installation

### Clone Repository

```bash
git clone https://github.com/your-username/social-media-web-app.git
cd social-media-web-app
```

### Create Virtual Environment

```bash
python -m venv venv
```

### Activate Environment

#### Windows

```bash
venv\Scripts\activate
```

#### macOS/Linux

```bash
source venv/bin/activate
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Configure Environment Variables

Create a `.env` file:

```env
FIREBASE_API_KEY=your_key
MONGODB_URI=your_mongodb_uri
AZURE_STORAGE_CONNECTION_STRING=your_connection_string
```

### Run Application

```bash
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/
```

---

## Learning Outcomes

This project demonstrates practical experience in:

* Full-Stack Web Development
* Authentication and Authorization
* Database Design with MongoDB
* Cloud Storage Integration
* Social Media Platform Development
* CRUD Operations
* Session Management
* Secure File Upload Handling

---

## Future Enhancements

* Like and dislike functionality
* Comment system
* Real-time notifications
* Direct messaging
* Hashtags and trending topics
* Dark mode support
* Mobile-responsive UI improvements

---

## Author

**Tittu Erothu**

Graduate Software Engineer | Full-Stack Developer

* GitHub: https://github.com/Tittuerothu
* LinkedIn: https://linkedin.com/in/tittu-erothu

---

## License

This project is developed for educational and academic purposes.
