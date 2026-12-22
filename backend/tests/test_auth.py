def test_signup_login_logout_and_me(client):
    signup = client.post("/api/auth/signup", json={"email": "User@Example.com", "password": "password123", "name": "Test User"})
    assert signup.status_code == 200
    body = signup.json()
    assert set(body) == {"token", "user"}
    token = body["token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["profile"]["diet"] == "veg"
    duplicate = client.post("/api/auth/signup", json={"email": "user@example.com", "password": "password123", "name": "Other"})
    assert duplicate.status_code == 409
    wrong = client.post("/api/auth/login", json={"email": "user@example.com", "password": "wrongpass"})
    assert wrong.status_code == 401
    logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout.status_code == 200
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
