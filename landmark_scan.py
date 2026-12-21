"""Inspect local 2018 Volusia sample heights before modeling airport silhouettes."""
from sitegeo import ROOT,np,read_json,save_json
from PIL import Image,ImageDraw,ImageFont
folder=ROOT/'Results'/'Landmarks'
folder.mkdir(exist_ok=True)
def load():
    p=np.load(ROOT/'Data/Lidar/district.npy',mmap_mode='r')
    return p[(abs(p[:,0])<1300)&(abs(p[:,1])<840)]
def within(p,center,half):
    return p[np.all(abs(p[:,:2]-center)<half,axis=1)]
if __name__=='__main__':
    p=load()
    env=np.array(read_json('Results/envelopes.json')['items'])
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(2,2,figsize=(15,10),dpi=110)
    fig.patch.set_facecolor('#0e1824')
    for ax,(title,center,half) in zip(axes.ravel(),[
         ('South complex',(235,-125),(70,55)),('Structures east of complex',(382,-38),(50,35)),
         ('Terminal west',(-248,483),(204,159)),('Terminal east',(8,506),(150,130))]):
        q=within(p,center,half)
        q=q[q[:,2]>=2]
        roof=within(env,center,half)
        print(title,len(q),'roof centres',np.round(roof[:,:3],1))
        ax.set_facecolor('#142536')
        ax.set_title(title,color='white')
        ax.tick_params(colors='white',labelsize=8)
        ax.grid(alpha=.08)
        ax.set_aspect('equal')
        scatter=ax.scatter(q[:,0],q[:,1],s=4,c=q[:,2],cmap='viridis',vmin=1,vmax=32,lw=0)
        ax.scatter(roof[:,0],roof[:,1],marker='+',s=65,color='white',lw=1)
        ax.set_xlim(center[0]-half[0],center[0]+half[0])
        ax.set_ylim(center[1]-half[1],center[1]+half[1])
    fig.subplots_adjust(top=.92,left=.04,right=.91,bottom=.06,wspace=.15,hspace=.20)
    cbar=fig.colorbar(scatter,ax=axes,shrink=.8,pad=.01)
    cbar.ax.tick_params(colors='white')
    cbar.set_label('Local height (m)',color='white')
    fig.savefig(folder/'Height.png')
    plt.close(fig)
    z=within(p,[222,-115],[20,20])
    for j in range(0,34,2):
        q=z[(z[:,2]>=j)&(z[:,2]<j+2)]
        if len(q):
            print(j,len(q),np.round(np.percentile(q[:,:2],[2,98],axis=0).ravel(),1))
