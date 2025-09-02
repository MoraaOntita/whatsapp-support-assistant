# LagosMums AI Assistant

An AI-powered support assistant for LagosMums to help answer frequently asked questions and provide immediate support on WhatsApp and via a website landing page — even when the community managers or therapists are unavailable.

---

## Project Overview

This AI tool will:
- Answer common questions from LagosMums users automatically.
- Ingest documents from LagosMums’ Google Drive and blog posts.
- Be accessible via WhatsApp and a website landing page (with secure sign-up/login).
- Store and manage chat history for better context and improvements.

---

## Tech Stack

### **Backend**
- **Python + FastAPI**  
  Fast, modern, and lightweight web framework for building robust APIs.

### **AI & Vector Store**
- **OpenAI LLM**  
  For generating accurate answers to user queries.
- **Pinecone Vector Database**  
  For semantic search and retrieval of information from ingested LagosMums documents.

### **Data Sources**
- **Google Drive API**  
  To fetch and ingest internal LagosMums documents.
- **Web Scraper**  
  To automatically scrape LagosMums blog posts for up-to-date content.

### **WhatsApp Integration**
- **Meta**  
  To connect the AI assistant to WhatsApp and handle messaging securely.

### **User Management & Authentication**
- **Supabase**  
  To handle user accounts (sign up, login) and store chat history.

### **Deployment**
- **Render**  
  Simple, cost-effective platform for deploying the FastAPI backend.

---

## Why This Tech Stack

- **Custom-coded backend:** Easier to maintain, adapt, and scale vs. no-code tools.
- **FastAPI:** Lightweight and ideal for building AI APIs.
- **OpenAI:** Reliable large language model for natural language understanding.
- **Pinecone:** Best-in-class vector search to handle embeddings at scale.
- **Meta:** For WhatsApp Business API.
- **Supabase:** Simple alternative to Firebase for authentication and real-time data storage.
- **Render:** Developer-friendly, supports CI/CD, free tier options.

---

## 👥 Contributors

- Developer: *Moraa Ontita*
- Founder: Yetty Williams

---

## 📞 Contact

Questions? Reach out to nyamusiontita@gmail.com or Yetty@lagosmums.com.

---

