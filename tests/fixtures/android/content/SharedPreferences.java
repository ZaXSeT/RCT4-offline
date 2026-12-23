package android.content;

import java.util.HashMap;
import java.util.Map;

/** Only the subset of preferences used by the offline transaction. */
public class SharedPreferences {
    private Map<String, Object> data = new HashMap<>();
    public boolean contains(String key) { return data.containsKey(key); }
    public String getString(String key, String def) { return (String)data.getOrDefault(key, def); }
    public long getLong(String key, long def) { return (long)data.getOrDefault(key, def); }
    public boolean getBoolean(String key, boolean def) { return (boolean)data.getOrDefault(key, def); }
    public Editor edit() { return new Editor(); }
    public class Editor {
        private final Map<String, Object> next = new HashMap<>(data);
        public Editor putString(String key, String value) { next.put(key, value); return this; }
        public Editor putLong(String key, long value) { next.put(key, value); return this; }
        public Editor putBoolean(String key, boolean value) { next.put(key, value); return this; }
        public Editor remove(String key) { next.remove(key); return this; }
        public boolean commit() { data = next; return true; }
        public void apply() { commit(); }
    }
}
