# LagosMums AI Assistant

An AI-powered support assistant for LagosMums to help answer frequently asked questions and provide immediate support on WhatsApp and via a website landing page — even when the community managers or therapists are unavailable.

---

## 📌 Project Overview

This AI tool will:
- Answer common questions from LagosMums users automatically.
- Ingest documents from LagosMums’ Google Drive and blog posts.
- Be accessible via WhatsApp and a website landing page (with secure sign-up/login).
- Store and manage chat history for better context and improvements.

---

## ⚙️ Tech Stack

### 🐍 **Backend**
- **Python + FastAPI**  
  Fast, modern, and lightweight web framework for building robust APIs.

### 🧠 **AI & Vector Store**
- **OpenAI LLM**  
  For generating accurate answers to user queries.
- **Pinecone Vector Database**  
  For semantic search and retrieval of information from ingested LagosMums documents.

### ☁️ **Data Sources**
- **Google Drive API**  
  To fetch and ingest internal LagosMums documents.
- **Web Scraper**  
  To automatically scrape LagosMums blog posts for up-to-date content.

### 💬 **WhatsApp Integration**
- **Twilio Business API**  
  To connect the AI assistant to WhatsApp and handle messaging securely.

### 🔑 **User Management & Authentication**
- **Supabase**  
  To handle user accounts (sign up, login) and store chat history.

### 🚀 **Deployment**
- **Render**  
  Simple, cost-effective platform for deploying the FastAPI backend.

---

## ✅ Why This Tech Stack

- **Custom-coded backend:** Easier to maintain, adapt, and scale vs. no-code tools.
- **FastAPI:** Lightweight and ideal for building AI APIs.
- **OpenAI:** Reliable large language model for natural language understanding.
- **Pinecone:** Best-in-class vector search to handle embeddings at scale.
- **Twilio:** Trusted provider for WhatsApp Business API.
- **Supabase:** Simple alternative to Firebase for authentication and real-time data storage.
- **Render:** Developer-friendly, supports CI/CD, free tier options.

---

## 📋 Key Questions for LagosMums

1. Do you want to approve all the documents to be ingested?  
2. Do you have permission to scrape and reuse blog content in the AI assistant?  
3. Should the WhatsApp assistant be always-on, or only reply during certain hours?  
4. Should the website AI assistant be members-only or public after login?
5. How do you want to handle sensitive/mental health topics that might need escalation to a real therapist?
6. Should the chat history be visible to the user or only stored internally?
7. Do you need multi-language support (e.g., Yoruba, Pidgin)?
8. Should we add analytics to monitor usage and questions asked?

---

## 🗂️ Next Steps

- ✅ Confirm tech stack with LagosMums.
- ✅ Get Twilio Business API approval for WhatsApp.
- ✅ Gather documents + confirm scraping permissions.
- ✅ Setup Supabase project for user auth and database.
- ✅ Build and deploy FastAPI backend on Render.
- ✅ Test integration with WhatsApp and website landing page.

---

## 👥 Contributors

- Developer: *Your Name*
- Founder: Yetty Williams

---

## 📞 Contact

Questions? Reach out to [Your Email] or [Yetty’s Email].

---

