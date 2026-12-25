//! Runs a model on the graphics card through Windows ML, which is part of Windows. Everywhere else, and wherever this fails, onnxruntime computes on the processor.
//! The answers are the same; what changes is that the processor stays free.

#[cfg(windows)]
mod card {
    use std::{sync::{mpsc::{channel, Sender}, Once}, thread};
    use windows::{core::{Interface, Result, HSTRING}, Win32::System::Com::CoIncrementMTAUsage, AI::MachineLearning::{LearningModel, LearningModelBinding, LearningModelDevice, LearningModelDeviceKind, LearningModelSession, LearningModelSessionOptions, TensorFloat}};

    type Ask = (Vec<f32>, Sender<std::result::Result<Vec<f32>, String>>);
    pub struct Net { tx: Sender<Ask> }
    struct Open { s: LearningModelSession, i: HSTRING, o: HSTRING, n: usize }

    impl Open {
        fn new(path: &str, n: usize) -> Result<Open> {
            let m = LearningModel::LoadFromFilePath(&HSTRING::from(path))?; let (i, o) = (m.InputFeatures()?.GetAt(0)?.Name()?, m.OutputFeatures()?.GetAt(0)?.Name()?); let d = LearningModelDevice::Create(LearningModelDeviceKind::DirectXHighPerformance)?;
            let q = LearningModelSessionOptions::new()?; q.SetCloseModelOnSessionCreation(true)?; Ok(Open { s: LearningModelSession::CreateFromModelOnDeviceWithSessionOptions(&m, &d, &q)?, i, o, n })
        }
        fn run(&self, x: &[f32]) -> Result<Vec<f32>> {
            let n = self.n as i64; let b = LearningModelBinding::CreateFromSession(&self.s)?; b.Bind(&self.i, &TensorFloat::CreateFromShapeArrayAndDataArray(&[1, 3, n, n], x)?)?;
            let t: TensorFloat = self.s.Evaluate(&b, &HSTRING::new())?.Outputs()?.Lookup(&self.o)?.cast()?; let mut y = vec![0f32; self.n * self.n]; t.GetAsVectorView()?.GetMany(0, &mut y)?; Ok(y)
        }
    }

    impl Net {
        /// The model lives on a thread of its own and answers one question after the other. It leaves the card when the last `Net` goes.
        pub fn open(path: String, n: usize) -> std::result::Result<Net, String> {
            static COM: Once = Once::new(); COM.call_once(|| { let _ = unsafe { CoIncrementMTAUsage() }; });       // COM stays up as long as the program: what it hands out must not go with the thread that asked first
            let (tx, rx) = channel::<Ask>(); let (rt, rr) = channel();
            thread::Builder::new().name("eisencut-net".into()).spawn(move || {
                match Open::new(&path, n) { Ok(m) => { let _ = rt.send(Ok(())); for (x, tx) in rx { let _ = tx.send(m.run(&x).map_err(|e| e.message())); } let _ = m.s.Close(); } Err(e) => { let _ = rt.send(Err(e.message())); } }
            }).map_err(|e| e.to_string())?;
            rr.recv().map_err(|e| e.to_string())??; Ok(Net { tx })
        }
        pub fn run(&self, x: Vec<f32>) -> std::result::Result<Vec<f32>, String> { let (tx, rx) = channel(); self.tx.send((x, tx)).map_err(|e| e.to_string())?; rx.recv().map_err(|e| e.to_string())? }
    }
}

#[cfg(not(windows))]
mod card {
    pub struct Net;
    impl Net {
        pub fn open(_: String, _: usize) -> Result<Net, String> { Err("only on Windows".into()) }
        pub fn run(&self, _: Vec<f32>) -> Result<Vec<f32>, String> { Err("only on Windows".into()) }
    }
}
pub use card::Net;
