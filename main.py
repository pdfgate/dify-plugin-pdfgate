from dify_plugin import DifyPluginEnv, Plugin

# A render waits for the page to load, so allow more than the default request time.
plugin = Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=600))

if __name__ == "__main__":
    plugin.run()
