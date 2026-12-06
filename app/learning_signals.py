def learning_summary(store, scope):
    return store.classroom_client.call('practice',cid=scope)
