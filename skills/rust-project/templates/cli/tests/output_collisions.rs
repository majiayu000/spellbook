use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

static NEXT_FIXTURE: AtomicU64 = AtomicU64::new(0);

struct Fixture(PathBuf);

impl Fixture {
    fn new() -> Self {
        let id = NEXT_FIXTURE.fetch_add(1, Ordering::Relaxed);
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = std::env::temp_dir().join(format!(
            "spellbook-cli-output-{}-{nanos}-{id}",
            std::process::id()
        ));
        fs::create_dir(&root).unwrap();
        Self(root)
    }

    fn write(&self, relative: &str, content: &str) -> PathBuf {
        let path = self.0.join(relative);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(&path, content).unwrap();
        path
    }

    fn run(&self, input: &Path, output: &Path) -> Output {
        Command::new(env!("CARGO_BIN_EXE_mycli"))
            .env_clear()
            .current_dir(&self.0)
            .args(["process", "--format", "text", "--output"])
            .arg(output)
            .arg(input)
            .output()
            .unwrap()
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn assert_refused(run: Output) {
    assert!(!run.status.success(), "existing output was accepted");
    assert!(
        String::from_utf8_lossy(&run.stderr).contains("failed to create new output"),
        "{}",
        String::from_utf8_lossy(&run.stderr)
    );
}

#[test]
fn input_cannot_be_overwritten_in_its_own_directory() {
    let fixture = Fixture::new();
    let input = fixture.write("sample.txt", "original input");
    let run = fixture.run(&input, &fixture.0);
    assert_eq!(fs::read_to_string(&input).unwrap(), "original input");
    assert_refused(run);
}

#[test]
fn hard_link_alias_cannot_overwrite_input() {
    let fixture = Fixture::new();
    let input = fixture.write("src/sample.txt", "original input");
    let output = fixture.0.join("out");
    fs::create_dir(&output).unwrap();
    let alias = output.join("sample.txt");
    fs::hard_link(&input, &alias).unwrap();
    let run = fixture.run(&input, &output);
    assert_eq!(fs::read_to_string(&input).unwrap(), "original input");
    assert_eq!(fs::read_to_string(&alias).unwrap(), "original input");
    assert_refused(run);
}

#[cfg(unix)]
#[test]
fn dangling_output_symlink_is_not_followed() {
    let fixture = Fixture::new();
    let input = fixture.write("src/sample.txt", "original input");
    let output = fixture.0.join("out");
    fs::create_dir(&output).unwrap();
    let target = fixture.0.join("unrequested.txt");
    let alias = output.join("sample.txt");
    std::os::unix::fs::symlink(&target, &alias).unwrap();
    let run = fixture.run(&input, &output);
    assert!(!target.exists(), "output followed a dangling symlink");
    assert_eq!(fs::read_link(&alias).unwrap(), target);
    assert_refused(run);
}

#[test]
fn unrelated_existing_output_is_not_replaced() {
    let fixture = Fixture::new();
    let input = fixture.write("src/sample.txt", "original input");
    let existing = fixture.write("out/sample.txt", "preserved output");
    let run = fixture.run(&input, existing.parent().unwrap());
    assert_eq!(fs::read_to_string(&input).unwrap(), "original input");
    assert_eq!(fs::read_to_string(&existing).unwrap(), "preserved output");
    assert_refused(run);
}

#[test]
fn a_new_output_file_is_created_normally() {
    let fixture = Fixture::new();
    let input = fixture.write("src/sample.txt", "original input");
    let output = fixture.0.join("out");
    let run = fixture.run(&input, &output);
    assert!(run.status.success(), "{}", String::from_utf8_lossy(&run.stderr));
    assert_eq!(fs::read_to_string(&input).unwrap(), "original input");
    assert_eq!(
        fs::read_to_string(output.join("sample.txt")).unwrap(),
        "ORIGINAL INPUT"
    );
}
