if __name__ == "__main__":
    import uvicorn

    uvicorn.run("parcel.api:app", host="127.0.0.1", port=8766)
